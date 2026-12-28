part of 'main.dart';

const appVersion = '0.8.0';
const repository = 'ROUTER4747/hsr_worker';
const releaseUrl = 'https://github.com/$repository/releases/latest';

bool newerRelease(String tag, [String current = appVersion]) {
  if (!RegExp(r'^v?\d{1,6}\.\d{1,6}\.\d{1,6}$').hasMatch(tag)) return false;
  final a = tag.replaceFirst('v', '').split('.').map(int.parse).toList();
  final b = current.split('.').map(int.parse).toList();
  for (int i = 0; i < 3; i++) {
    if (a[i] != b[i]) return a[i] > b[i];
  }
  return false;
}

Future<String> latestRelease() async {
  // Use the signed-in user's GitHub CLI for private repositories.
  // Never ship a token, read a credential file or sign a user in.
  final exe = Platform.isMacOS && File('/opt/homebrew/bin/gh').existsSync()
      ? '/opt/homebrew/bin/gh'
      : 'gh';
  const endpoint = 'repos/$repository/releases/latest';
  try {
    final p = await Process.start(
      exe,
      ['api', '--hostname', 'github.com', endpoint, '--jq', '.tag_name'],
      environment: {'GH_PROMPT_DISABLED': '1', 'GH_NO_UPDATE_NOTIFIER': '1'},
    );
    final out = p.stdout.transform(utf8.decoder).join();
    p.stderr.drain<void>();
    if (await p.exitCode.timeout(
          const Duration(seconds: 8),
          onTimeout: () {
            p.kill();
            return -1;
          },
        ) ==
        0) {
      return (await out).trim();
    }
  } on ProcessException {
    // Public releases do not require a local CLI.
  }
  final client = HttpClient()..connectionTimeout = const Duration(seconds: 5);
  try {
    final req = await client.getUrl(Uri.https('api.github.com', '/$endpoint'));
    req.headers.set('User-Agent', 'HSR-Worker/$appVersion');
    final response = await req.close().timeout(const Duration(seconds: 6));
    if (response.statusCode == 404)
      throw const HttpException(
        'Private repository. Sign in with GitHub CLI to check for updates.',
      );
    if (response.statusCode != 200)
      throw const HttpException('GitHub is unavailable. Try again later.');
    final body = await response
        .transform(utf8.decoder)
        .join()
        .timeout(const Duration(seconds: 6));
    return jsonDecode(body)['tag_name'] as String;
  } finally {
    client.close(force: true);
  }
}

extension Updates on DeskState {
  Future<void> checkUpdates() async {
    if (checking) return;
    checking = true;
    String result;
    try {
      final tag = await latestRelease();
      if (!mounted) return;
      if (newerRelease(tag)) {
        result = 'HSR Worker $tag is available';
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(result),
            duration: const Duration(seconds: 15),
            action: SnackBarAction(
              label: 'View release',
              onPressed: openReleases,
            ),
          ),
        );
      } else {
        result = 'Up to date · $appVersion';
      }
    } on HttpException catch (e) {
      result = e.message;
    } catch (_) {
      result = 'Update check unavailable. Check your connection.';
    }
    checking = false;
    if (mounted) updateStatus.value = result;
  }

  Future<void> openReleases() async {
    try {
      final result = await Process.run(
        Platform.isWindows
            ? 'explorer.exe'
            : Platform.isMacOS
            ? '/usr/bin/open'
            : 'xdg-open',
        [releaseUrl],
      );
      if (result.exitCode != 0 && !Platform.isWindows)
        throw const FileSystemException();
    } on IOException {
      if (mounted) notify(releaseUrl);
    }
  }
}
