import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;

// Use the Material implementation bundled with the pinned Flutter SDK.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

part 'design.dart';
part 'diagnostics.dart';
part 'farm.dart';
part 'console.dart';
part 'queue.dart';
part 'weekly.dart';
part 'updates.dart';
part 'accounts.dart';

typedef Json = Map<String, dynamic>;
const types = {
  'cave': 'Relics',
  'ornament': 'Ornaments',
  'gold': 'EXP & credits',
  'red': 'Traces',
  'shade': 'Ascension',
};
const full = {
  'cave': 'Cavern of Corrosion',
  'ornament': 'Planar Ornaments',
  'gold': 'Calyx (Golden)',
  'red': 'Calyx (Crimson)',
  'shade': 'Stagnant Shadow',
};
const fees = {'ornament': 40, 'cave': 40, 'gold': 10, 'red': 10, 'shade': 30};
const tier = {
  'ornament': 'V',
  'cave': 'VI',
  'gold': 'V',
  'red': 'VI',
  'shade': 'IV',
};
const flags = {
  'assign': 'Assignments',
  'daily': 'Daily Training',
  'mail': 'Mail',
  'achievements': 'Achievements',
  'pass': 'Nameless Honor',
  'support': 'Support',
  'calendar': 'Login calendar',
  'energy': 'Power',
  'monthly': 'Express Supply Pass',
};
String iconFor(String k) =>
    const {
      'achievements': 'reports',
      'pass': 'bp',
      'energy': 'item11',
      'monthly': 'item1',
    }[k] ??
    k;
String two(int n) => n.toString().padLeft(2, '0');

class Dungeon {
  final Json data;
  Dungeon(this.data);
  int get id => data['id'];
  String get name => data['name'];
  String get kind => data['kind'];
  String get place => data['place'];
  int get price => fees[kind]!;
  List<Json> get loot => (data['loot'] as List).cast<Json>();
  String get search =>
      [name, place, for (final l in loot) l['en']].join(' ').toLowerCase();
}

Json itemLabels = {};
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final list =
      jsonDecode(await rootBundle.loadString('assets/catalog.json')) as List;
  itemLabels = jsonDecode(await rootBundle.loadString('assets/items.json'));
  runApp(Worker(list.map((v) => Dungeon(v)).toList()));
}

class Worker extends StatelessWidget {
  final List<Dungeon> catalog;
  final bool offlineTest;
  const Worker(this.catalog, {super.key, this.offlineTest = false});
  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'HSR Worker',
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      brightness: Brightness.dark,
      colorScheme: const ColorScheme.dark(
        primary: gold,
        secondary: gold,
        surface: panel,
        onPrimary: ink,
      ),
      fontFamily: 'Helvetica Neue',
      scaffoldBackgroundColor: night,
      textSelectionTheme: TextSelectionThemeData(
        selectionColor: gold.withAlpha(75),
        cursorColor: gold,
      ),
      tooltipTheme: const TooltipThemeData(
        waitDuration: Duration(milliseconds: 450),
      ),
      snackBarTheme: const SnackBarThemeData(
        behavior: SnackBarBehavior.floating,
        width: 480,
        backgroundColor: ivory,
        contentTextStyle: TextStyle(color: ink, fontSize: 15),
      ),
    ),
    home: Desk(catalog, offlineTest: offlineTest),
  );
}

class Desk extends StatefulWidget {
  final List<Dungeon> catalog;
  final bool offlineTest;
  const Desk(this.catalog, {super.key, required this.offlineTest});
  @override
  State<Desk> createState() => DeskState();
}

class DeskState extends State<Desk> {
  Process? process;
  Completer<String>? diagnosticReply;
  bool exporting = false;
  Timer? timer;
  final excluded = <String>{};
  bool allAccounts = false, checking = false;
  final updateStatus = ValueNotifier<String>('Checking for updates…');
  final frame = ValueNotifier<Json?>(null);
  int page = 0, team = 1, count = 1;
  bool runs = false,
      advanced = false,
      closeGame = false,
      manual = false,
      starting = false,
      loaded = false;
  String kind = 'cave',
      query = '',
      device = '',
      usbHint = 'Checking connection…',
      report = '',
      status = '',
      matchLine = '',
      stage = '';
  Json? lastTeam;
  String? file;
  bool acceptTerms = false;
  List<Json> profiles = [];
  bool live = false,
      busy = false,
      auto = false,
      paused = false,
      farming = false,
      after = false,
      stopping = false;
  final List<String> logs = [];
  List<String> reports = [], supports = [];
  List pending = [];
  bool bound = false;
  int spent = 0;
  int weeklyIndex = 0;
  bool openingMode = false;
  bool openCurrencyOnConnect = false;
  Json usage = {};
  int? selected;
  final picks = <String, int>{};
  final tasks = flags.keys.toSet();
  Json queue = {
    'mode': 'queue',
    'day': 240,
    'session': 120,
    'keep': 0,
    'targets': <Json>[],
  };
  List<Json> get targets => (queue['targets'] as List).cast<Json>();
  List<Dungeon> get catalog => widget.catalog;
  Dungeon byId(int id) => catalog.firstWhere((d) => d.id == id);
  Dungeon? get target => selected == null ? null : byId(selected!);
  bool get available =>
      loaded && !starting && !busy && !stopping && device.isNotEmpty;
  bool get canPay => available && pending.isEmpty;
  Json get quick => {
    'mode': runs ? 'runs' : 'all',
    'id': selected,
    'team': team,
    'count': count,
  };
  final search = TextEditingController();
  void edit(VoidCallback fn) => setState(fn);
  @override
  void initState() {
    super.initState();
    if (!widget.offlineTest) {
      openCurrencyOnConnect =
          Platform.environment['HSR_OPEN_MODE'] == 'currency';
      connect();
      checkUpdates();
    }
  }

  @override
  void dispose() {
    timer?.cancel();
    process?.stdin.close();
    frame.dispose();
    updateStatus.dispose();
    search.dispose();
    super.dispose();
  }

  Future<void> connect() async {
    try {
      final bin = File(Platform.resolvedExecutable).parent.parent.path;
      final p = await Process.start(
        Platform.isMacOS
            ? '$bin/Resources/WorkerService/WorkerService'
            : File(Platform.resolvedExecutable).parent.uri
                  .resolve(
                    Platform.isWindows
                        ? 'WorkerService/WorkerService.exe'
                        : 'WorkerService/WorkerService',
                  )
                  .toFilePath(),
        [],
        environment: {'PYTHONUTF8': '1'},
      );
      if (!mounted) {
        p.stdin.close();
        return;
      }
      process = p;
      p.stdin.encoding = utf8;
      p.stderr.drain<void>();
      p.stdout
          .transform(utf8.decoder)
          .transform(const LineSplitter())
          .listen(
            (line) {
              if (!mounted || process != p) return;
              try {
                receive(jsonDecode(line));
              } catch (e) {
                if (line.startsWith('{')) notify('Invalid service response');
              }
            },
            onDone: () {
              if (mounted && process == p) {
                timer?.cancel();
                setState(() {
                  process = null;
                  loaded = busy = live = starting = false;
                  device = '';
                  usbHint = 'Service is stopped. Restart the application.';
                });
                notify(usbHint);
              }
            },
          );
      p.stdin.done.catchError((Object e) {});
      send('init');
      send('probe');
      timer = Timer.periodic(const Duration(seconds: 4), (t) {
        if (!live) send('probe');
      });
    } catch (e) {
      if (mounted)
        setState(() => usbHint = 'Could not start the service for USB');
    }
  }

  void send(String op, [Json? args]) {
    final authorize = acceptTerms && (op == 'run' || op == 'weekly');

    process?.stdin.writeln(
      jsonEncode({'op': op, ...?args, if (authorize) 'acceptTerms': true}),
    );
  }

  void notify(String text) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(text)));
  }

  void receive(Json v) {
    final event = v['event'];
    if (event == 'diagnosticSaved' || event == 'diagnosticError') {
      final reply = diagnosticReply;
      if (reply != null && !reply.isCompleted) reply.complete(v['file'] ?? '');
      return;
    }
    if (event == 'frame') {
      if (live) {
        v['bytes'] = base64Decode(v.remove('image'));
        frame.value = v;
      }
      return;
    }
    setState(() {
      switch (event) {
        case 'usb':
          device = v['model'] ?? '';
          usbHint = v['error'] ?? 'Android ${v['android']}  ·  USB';
        case 'data':
          if (v['profiles'] != null) profiles = List<Json>.from(v['profiles']);
          if (v['acceptTerms'] != null) acceptTerms = v['acceptTerms'] == true;
          pending = v['pending'];
          spent = v['spent'];
          usage = Json.from(v['counts']);
          bound = v['bound'];
          if (v.containsKey('queue')) {
            queue = v['queue'];
            supports = List<String>.from(v['supports']);
            final q = v['quick'];
            if (q != null) {
              select(byId(q['id']));
              team = q['team'];
              runs = q['mode'] == 'runs';
              count = q['count'];
            }
            loaded = true;
          }
        case 'reports':
          reports = List<String>.from(v['items']);
          if (reports.isNotEmpty && report.isEmpty)
            send('read', {'file': reports.first});
        case 'report':
          file = v['file'];
          report = v['text'];
          if (v['finished'] == true) {
            page = openingMode ? 2 : 3;
            if (openingMode) status = report.trim().split('\n').last;
            openingMode = false;
            manual = false;
          }
        case 'state':
          live = v['live'];
          busy = v['busy'];
          auto = v['auto'];
          paused = v['paused'];
          stopping = v['stopping'];
          after = v['after'];
          farming = v['farm'];
          if (!live) {
            manual = false;
            frame.value = null;
          }
          if (!busy) {
            stage = '';
            matchLine = '';
          }
        case 'roster':
          lastTeam = Json.from(v['team']);
        case 'match':
          matchLine = v['text'];
        case 'started':
          lastTeam = null;
          starting = false;
          manual = false;
          page = 2;
          status = 'Connecting…';
        case 'saved':
          notify('Plan saved');
        case 'note':
        case 'stage':
        case 'error':
          status = v['text'];
          if (event == 'stage') stage = status;
          logs.insert(
            0,
            '${DateTime.now().toString().substring(11, 19)}   $status',
          );
          if (logs.length > 300) logs.removeLast();
          if (event == 'error') {
            openingMode = false;
            starting = false;
            notify(status);
          }
      }
    });
    // A one-shot launch shortcut only navigates to the Currency Wars lobby.
    if (openCurrencyOnConnect && available && !live && event == 'usb') {
      openCurrencyOnConnect = false;
      openingMode = true;
      starting = true;
      send('weekly', {'mode': 'currency', 'action': 'open'});
    }
  }

  void select(Dungeon d) {
    selected = d.id;
    kind = d.kind;
    picks[kind] = d.id;
    count = count.clamp(1, 300 ~/ d.price);
  }

  void go(int i) {
    setState(() {
      page = i;
      manual = false;
    });
    if (i != 2) send('refresh');
  }

  Future<bool> confirm(String title, String text, String label) async =>
      await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          backgroundColor: panel,
          title: Text(title),
          content: SizedBox(width: 405, child: Text(text, style: tx(15))),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancel'),
            ),
            action(label, () => Navigator.pop(ctx, true), primary: true),
          ],
        ),
      ) ??
      false;
  Future<void> launch({
    bool collect = false,
    Json? cfg,
    int? only,
    bool hand = false,
  }) async {
    if (!available) return;
    final multi = allAccounts && !hand && cfg == null;
    if (multi || ((cfg == null || !collect) && (!live || collect))) {
      final ok = await confirm(
        collect ? 'Collect rewards?' : 'Open HSR?',
        [
          if (!live) 'The game will restart on a virtual display.',
          if (multi)
            'Check all ${profiles.length} saved Europe accounts, starting with the current one.',
          if (!hand && acceptTerms)
            'HSR Worker may accept the current Terms of Service and Privacy Policy for the selected accounts during this run.',
          if (!hand)
            collect
                ? 'Claim selected free rewards without spending power.'
                : 'Check selected sections without collecting rewards or starting battles.',
        ].join(' '),
        'Continue',
      );
      if (!ok || !mounted || !available) return;
    }
    if (collect && cfg != null && !canPay) return;
    setState(() => starting = true);
    send(hand ? 'manual' : 'run', {
      'action': collect ? 'collect' : 'check',
      'tasks': tasks.where((s) => s != 'monthly').toList(),
      'monthly': tasks.contains('monthly'),
      'close': closeGame,
      if (multi) 'allAccounts': true,
      if (cfg != null) 'config': cfg,
      if (only != null) 'only': only,
    });
  }

  @override
  Widget build(BuildContext context) {
    final narrow = MediaQuery.sizeOf(context).width < 1180;
    final pad = narrow ? 18.0 : 30.0;
    return CallbackShortcuts(
      bindings: {
        const SingleActivator(LogicalKeyboardKey.escape): () {
          if (live && ModalRoute.of(context)!.isCurrent) send('stop');
        },
      },
      child: Focus(
        autofocus: true,
        child: Scaffold(
          body: Stack(
            children: [
              const Positioned.fill(
                child: RepaintBoundary(child: CustomPaint(painter: Sky())),
              ),
              Column(
                children: [
                  header(narrow),
                  if (live && page != 2) ...[
                    Container(
                      color: const Color(0xff29334b),
                      padding: EdgeInsets.symmetric(
                        horizontal: pad,
                        vertical: 5,
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: Text(
                              stopping
                                  ? 'Stopping…'
                                  : paused
                                  ? 'Session paused'
                                  : stage.isNotEmpty
                                  ? stage
                                  : 'Virtual display active',
                              style: tx(14, color: gold),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                          TextButton(
                            onPressed: () => go(2),
                            child: const Text('View game →'),
                          ),
                          if (auto)
                            TextButton(
                              onPressed: () => send('pause'),
                              child: Text(paused ? 'Continue' : 'Pause'),
                            ),
                          TextButton(
                            onPressed: () => send('stop'),
                            child: const Text('End session'),
                          ),
                        ],
                      ),
                    ),
                  ],
                  Expanded(
                    child: Padding(
                      padding: EdgeInsets.fromLTRB(pad, 18, pad, 18),
                      child: LayoutBuilder(
                        builder: (ctx, c) {
                          final h = page == 0
                              ? (advanced ? 548.0 : 536.0)
                              : 530.0;
                          final body = SizedBox(
                            height: math.max(h, c.maxHeight),
                            child: switch (page) {
                              0 => advanced ? queuePage() : farmPage(),
                              1 => rewardPage(),
                              2 => screenPage(),
                              4 => weeklyPage(),
                              5 => accountsPage(),
                              _ => reportPage(),
                            },
                          );
                          return c.maxHeight < h
                              ? SingleChildScrollView(child: body)
                              : body;
                        },
                      ),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget header(bool narrow) {
    const nav = [
      'Farm',
      'Rewards',
      'Game screen',
      'Reports',
      'Modes',
      'Accounts',
    ];
    const pics = ['farm', 'daily', 'screen', 'reports', 'guide', 'team'];
    return Container(
      height: 68,
      decoration: const BoxDecoration(
        color: Color(0x99101524),
        border: Border(bottom: BorderSide(color: line)),
      ),
      padding: EdgeInsets.symmetric(horizontal: narrow ? 16 : 28),
      child: Row(
        children: [
          const SizedBox(
            width: 37,
            height: 39,
            child: CustomPaint(painter: Emblem()),
          ),
          const SizedBox(width: 9),
          SizedBox(
            width: narrow ? 106 : 128,
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Text.rich(
                TextSpan(
                  text: 'HSR ',
                  style: tx(
                    narrow ? 18 : 21,
                    weight: FontWeight.w800,
                    spacing: .3,
                  ),
                  children: const [
                    TextSpan(
                      text: 'Worker',
                      style: TextStyle(color: gold),
                    ),
                  ],
                ),
              ),
            ),
          ),
          Expanded(
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  for (final i in [0, 1, 5, 4, 2, 3])
                    InkWell(
                      onTap: () => go(i),
                      child: AnimatedContainer(
                        height: 65,
                        duration: const Duration(milliseconds: 170),
                        padding: EdgeInsets.symmetric(
                          horizontal: narrow ? 9 : 17,
                        ),
                        decoration: BoxDecoration(
                          gradient: page == i
                              ? const LinearGradient(
                                  begin: Alignment.topCenter,
                                  end: Alignment.bottomCenter,
                                  colors: [
                                    Colors.transparent,
                                    Color(0x29f8cf82),
                                  ],
                                )
                              : null,
                          border: Border(
                            bottom: BorderSide(
                              color: page == i ? gold : Colors.transparent,
                              width: 3,
                            ),
                          ),
                        ),
                        child: Row(
                          children: [
                            if (!narrow) ...[
                              pic(pics[i], 24, tint: page == i ? gold : sub),
                              const SizedBox(width: 7),
                            ],
                            Text(
                              nav[i],
                              style: tx(
                                15,
                                color: page == i ? gold : sub,
                                weight: FontWeight.w600,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                ],
              ),
            ),
          ),
          Tooltip(
            message:
                'Save diagnostics and available screenshots on this computer',
            child: TextButton.icon(
              onPressed: exporting ? null : saveLog,
              icon: const Icon(Icons.bug_report_outlined, size: 19),
              label: Text(
                exporting ? 'Saving…' : 'Save log',
                style: tx(13, color: gold),
              ),
              style: TextButton.styleFrom(
                foregroundColor: gold,
                padding: const EdgeInsets.symmetric(horizontal: 8),
              ),
            ),
          ),
          const SizedBox(width: 6),
          Tooltip(
            message: usbHint,
            child: InkWell(
              onTap: settings,
              borderRadius: BorderRadius.circular(20),
              child: Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 8,
                ),
                decoration: BoxDecoration(
                  border: Border.all(color: line),
                  borderRadius: BorderRadius.circular(20),
                  color: night.withAlpha(125),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      Icons.usb_rounded,
                      color: device.isEmpty ? sub : mint,
                      size: 19,
                    ),
                    const SizedBox(width: 5),
                    ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 104),
                      child: Text(
                        device.isEmpty ? 'No USB' : device,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: tx(
                          13,
                          color: device.isEmpty ? sub : mint,
                          weight: FontWeight.w600,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(width: 7),
          IconButton(
            tooltip: 'Settings and connection',
            onPressed: settings,
            icon: pic('settings', 27, tint: ivory),
          ),
        ],
      ),
    );
  }
}
