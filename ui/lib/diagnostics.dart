part of 'main.dart';

extension SupportLog on DeskState {
  Future<void> saveLog() async {
    if (exporting) return;
    edit(() => exporting = true);
    try {
      final reply = diagnosticReply = Completer<String>();
      String name = '';
      if (process != null) {
        try {
          send('diagnostics');
          name = await reply.future.timeout(
            const Duration(seconds: 4),
            onTimeout: () => '',
          );
        } on StateError {
          name = '';
        }
      }
      if (name.isEmpty) {
        // The fallback must not depend on USB or the Python process.
        final now = DateTime.now();
        final home = Platform.environment['HOME'];
        if (home == null) throw const FileSystemException();
        final folder = Directory(
          '$home/Library/Application Support/HSR Worker/Exports',
        );
        await folder.create(recursive: true);
        final id = now.microsecondsSinceEpoch;
        name = 'HSR-Worker-$id.json';
        final file = File.fromUri(folder.uri.resolve(name));
        final private = RegExp(
          r'[^\s@]+@[^\s@]+|(?:token|password|serial|uid|bearer|authorization|cookie)\b[^\n]*|(?:/Users/|/home/|/private/)[^\n]*|\d{7,}|[a-f0-9]{16,}',
          caseSensitive: false,
        );
        await file.writeAsString(
          const JsonEncoder.withIndent('  ').convert({
            'version': '0.6.5',
            'created': now.toIso8601String(),
            'source': 'Flutter fallback',
            'page': page,
            'live': live,
            'busy': busy,
            'paused': paused,
            'stopping': stopping,
            'sequence': frame.value?['seq'],
            'events': [
              for (final line in logs.reversed)
                line.replaceAll(private, '[скрыто]'),
            ],
          }),
          flush: true,
        );
        await Process.run('/usr/bin/open', ['-R', file.path]);
      }
      if (mounted)
        notify('Сохранён $name. Проверь содержимое перед отправкой.');
    } on IOException {
      if (mounted)
        notify(
          'Не удалось сохранить лог. Проверь свободное место и права доступа.',
        );
    } finally {
      diagnosticReply = null;
      if (mounted) edit(() => exporting = false);
    }
  }
}
