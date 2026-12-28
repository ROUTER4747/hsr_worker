part of 'main.dart';

extension Console on DeskState {
  Future<void> settings() async {
    final r = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: panel,
        title: const Text('Connection and profile'),
        content: SizedBox(
          width: 460,
          child: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  device.isEmpty ? usbHint : '$device  ·  $usbHint',
                  style: tx(16, color: gold),
                ),
                gap(10),
                Text(
                  'Unlock the phone and allow debugging over USB. Select English text and server Europe. The game screen will appear on this computer.',
                  style: tx(15, color: sub),
                ),
                gap(8),
                StatefulBuilder(
                  builder: (context, update) => SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(
                      'Automatically accept HSR agreements',
                      style: tx(15),
                    ),
                    subtitle: Text(
                      'Accept the Terms of Service and Privacy Policy on all accounts, including future updates. Stays on until disabled.',
                      style: tx(13, color: sub),
                    ),
                    value: acceptTerms,
                    onChanged: busy || starting
                        ? null
                        : (v) {
                            update(() => acceptTerms = v);
                            send("consent", {"enabled": v});
                          },
                  ),
                ),
                gap(14),
                const Divider(color: line),
                gap(8),
                Text(
                  bound
                      ? 'Profile linked'
                      : 'The first battle links your profile',
                  style: tx(16),
                ),
                gap(6),
                Text(
                  'Spent today $spent power. Reset at 06:00 Minsk time.',
                  style: tx(14, color: sub),
                ),
                for (final row in pending) ...[
                  gap(12),
                  Text(
                    '${row[1]} · ${byId(row[2]).name} · × ${row[3]}\nBefore battle ${row[5]}, reserved ${row[4]} power.',
                    style: tx(14, color: gold),
                  ),
                  TextButton(
                    onPressed: busy ? null : () => Navigator.pop(ctx, row[0]),
                    child: const Text('Review pending battle'),
                  ),
                ],
                if (bound && pending.isEmpty)
                  TextButton(
                    onPressed: busy ? null : () => Navigator.pop(ctx, 'unbind'),
                    child: const Text('Unlink profile'),
                  ),
                const Divider(color: line),
                gap(8),
                Text(
                  'HSR Worker   •   $appVersion   /   ${Platform.operatingSystem}',
                  style: tx(13, color: sub),
                ),
                ValueListenableBuilder<String>(
                  valueListenable: updateStatus,
                  builder: (_, text, child) =>
                      Text(text, style: tx(13, color: gold)),
                ),
                Wrap(
                  children: [
                    TextButton(
                      onPressed: checkUpdates,
                      child: const Text('Check for updates'),
                    ),
                    TextButton(
                      onPressed: openReleases,
                      child: const Text('Releases'),
                    ),
                  ],
                ),
                gap(4),
                Text(
                  'Game artwork © HoYoverse · StarRailRes',
                  style: tx(13, color: sub),
                ),
              ],
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Close'),
          ),
        ],
      ),
    );
    if (!mounted || r == null) return;
    if (r == 'unbind') {
      if (await confirm(
        'Unlink profile?',
        'The next battle will link the verified account. History and limits are preserved.',
        'Unlink',
      ))
        send('unbind');
    } else if (await confirm(
      'Battle complete?',
      'Check the result in the game first. The full batch cost will count toward today’s spending.',
      'Close record',
    )) {
      send('ack', {'key': r});
    }
  }

  Widget rewardPage() => Column(
    children: [
      titleBar(
        'Rewards',
        end: Text('No power cost', style: tx(14, color: mint)),
      ),
      gap(10),
      Expanded(
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Expanded(
              flex: 6,
              child: block(
                Column(
                  children: [
                    Row(
                      children: [
                        Text(
                          'Reward sources',
                          style: tx(18, weight: FontWeight.w700),
                        ),
                        const Spacer(),
                        TextButton(
                          onPressed: busy
                              ? null
                              : () => edit(() {
                                  if (tasks.length == flags.length) {
                                    tasks.clear();
                                  } else {
                                    tasks.addAll(flags.keys);
                                  }
                                }),
                          child: Text(
                            tasks.length == flags.length
                                ? 'Clear all'
                                : 'Select all',
                          ),
                        ),
                      ],
                    ),
                    gap(8),
                    Expanded(
                      child: ListView(
                        children: [
                          for (final k in flags.keys)
                            Container(
                              decoration: const BoxDecoration(
                                border: Border(bottom: BorderSide(color: line)),
                              ),
                              child: CheckboxListTile(
                                contentPadding: const EdgeInsets.symmetric(
                                  horizontal: 6,
                                ),
                                secondary: pic(
                                  iconFor(k),
                                  30,
                                  tint: k == 'monthly' || k == 'energy'
                                      ? null
                                      : ivory,
                                ),
                                title: Text(flags[k]!, style: tx(16)),
                                value: tasks.contains(k),
                                onChanged: busy
                                    ? null
                                    : (v) => edit(() {
                                        if (v!) {
                                          tasks.add(k);
                                        } else {
                                          tasks.remove(k);
                                        }
                                      }),
                              ),
                            ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
            gap(20),
            Expanded(
              flex: 5,
              child: block(
                Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Expanded(child: art('hero1001', left: true)),
                    Padding(
                      padding: const EdgeInsets.all(19),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Text(
                            '${tasks.length} of ${flags.length} selected',
                            style: tx(20, color: gold, weight: FontWeight.bold),
                          ),
                          gap(10),
                          Text(
                            'Custom plans are under Accounts.',
                            style: tx(14, color: sub),
                          ),
                          SwitchListTile(
                            contentPadding: EdgeInsets.zero,
                            dense: true,
                            title: Text(
                              'All accounts  ·  ${profiles.length}',
                              style: tx(15),
                            ),
                            subtitle: Text(
                              'Shared reward selection',
                              style: tx(12, color: sub),
                            ),
                            value: allAccounts,
                            onChanged: busy || starting || profiles.isEmpty
                                ? null
                                : (v) => edit(() => allAccounts = v),
                          ),
                          SwitchListTile(
                            contentPadding: EdgeInsets.zero,
                            value: closeGame,
                            onChanged: busy
                                ? null
                                : (v) => edit(() => closeGame = v),
                            title: Text('Close game on success', style: tx(15)),
                          ),
                          if (device.isEmpty) ...[
                            Text(usbHint, style: tx(13, color: gold)),
                            gap(7),
                          ],
                          Row(
                            children: [
                              Expanded(
                                child: action(
                                  'Check only',
                                  available && tasks.isNotEmpty
                                      ? () => launch()
                                      : null,
                                ),
                              ),
                              gap(8),
                              Expanded(
                                child: action(
                                  'Collect rewards',
                                  available && tasks.isNotEmpty
                                      ? () => launch(collect: true)
                                      : null,
                                  primary: true,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
                padding: EdgeInsets.zero,
              ),
            ),
          ],
        ),
      ),
    ],
  );
  Widget screenPage() => Column(
    children: [
      titleBar(
        'Game screen',
        end: live
            ? action(
                stopping ? 'Stopping…' : 'End session  ·  Esc',
                stopping ? null : () => send('stop'),
                danger: true,
                icon: Icons.stop_circle_outlined,
                height: 36,
              )
            : Text('1280 × 720    /    USB', style: tx(14, color: sub)),
      ),
      gap(9),
      Expanded(
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Expanded(
                    child: block(
                      ValueListenableBuilder<Json?>(
                        valueListenable: frame,
                        builder: (_, v, child) {
                          if (v == null)
                            return Stack(
                              fit: StackFit.expand,
                              children: [
                                art('hero8002'),
                                Positioned(
                                  left: 22,
                                  bottom: 28,
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Text(
                                        live
                                            ? 'Waiting for a frame…'
                                            : 'No session',
                                        style: tx(26, weight: FontWeight.bold),
                                      ),
                                      gap(8),
                                      SizedBox(
                                        width: 285,
                                        child: Text(
                                          live
                                              ? 'The phone must remain unlocked.'
                                              : device.isEmpty
                                              ? usbHint
                                              : 'Start farming, collect rewards or open the game manually.',
                                          style: tx(15, color: sub),
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                            );
                          return Center(
                            child: AspectRatio(
                              aspectRatio: 16 / 9,
                              child: RemoteFrame(
                                v,
                                enabled: manual && !busy && !stopping,
                                send: (m) => send('gesture', m),
                              ),
                            ),
                          );
                        },
                      ),
                      padding: EdgeInsets.zero,
                    ),
                  ),
                  gap(10),
                  if (matchLine.isNotEmpty)
                    SizedBox(
                      height: 23,
                      child: Row(
                        children: [
                          Expanded(
                            child: Text(
                              matchLine,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: tx(14, color: sub),
                            ),
                          ),
                          if (lastTeam != null)
                            InkWell(
                              onTap: () => showRoster(lastTeam!),
                              child: Padding(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 6,
                                ),
                                child: Row(
                                  children: [
                                    const Icon(
                                      Icons.groups_outlined,
                                      color: gold,
                                      size: 18,
                                    ),
                                    gap(6),
                                    Text('Lineup', style: tx(14, color: gold)),
                                  ],
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                  SizedBox(
                    height: 44,
                    child: Text(
                      paused
                          ? 'Input paused. The battle can continue.'
                          : stage.isNotEmpty
                          ? stage
                          : status.isEmpty
                          ? 'The game is visible on this computer.'
                          : status,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: tx(15, color: gold),
                    ),
                  ),
                  Container(
                    height: matchLine.isEmpty ? 95 : 72,
                    color: night.withAlpha(160),
                    child: ListView.builder(
                      padding: const EdgeInsets.all(9),
                      itemCount: logs.length,
                      itemBuilder: (_, i) => Padding(
                        padding: const EdgeInsets.only(bottom: 4),
                        // SelectableText exposes an editable AX role on macOS.
                        // Prepending live lines can crash Flutter's native AX bridge.
                        child: GestureDetector(
                          onLongPress: () async {
                            final row = logs[i];
                            await Clipboard.setData(ClipboardData(text: row));
                            if (mounted) notify('Line copied');
                          },
                          child: Text(logs[i], style: tx(13, color: sub)),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
            gap(16),
            SizedBox(
              width: 277,
              child: block(
                ListView(
                  children: [
                    Text(
                      live
                          ? auto
                                ? 'Progress'
                                : 'Controls'
                          : 'Manual mode',
                      style: tx(19, weight: FontWeight.bold),
                    ),
                    gap(12),
                    if (!live)
                      action(
                        'Open HSR',
                        available ? () => launch(hand: true) : null,
                        primary: true,
                        icon: Icons.play_arrow_rounded,
                      ),
                    if (auto) ...[
                      action(
                        paused ? 'Continue' : 'Pause',
                        stopping ? null : () => send('pause'),
                        primary: true,
                        icon: paused
                            ? Icons.play_arrow_rounded
                            : Icons.pause_rounded,
                      ),
                      gap(9),
                      if (farming)
                        action(
                          after ? 'Stop requested' : 'Stop after batch',
                          after || stopping ? null : () => send('after'),
                        ),
                    ],
                    if (live)
                      ValueListenableBuilder<Json?>(
                        valueListenable: frame,
                        builder: (_, v, child) => Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            gap(12),
                            Text(
                              v?['title'] ?? 'Connection…',
                              style: tx(15, color: mint),
                            ),
                            gap(4),
                            if (v != null)
                              Text(
                                "Frame ${v['seq']}  ·  ${v['age']} ms",
                                style: tx(13, color: sub),
                              ),
                            if (!auto) ...[
                              SwitchListTile(
                                contentPadding: EdgeInsets.zero,
                                title: Text('Mouse input', style: tx(14)),
                                value: manual,
                                onChanged: busy || stopping || v == null
                                    ? null
                                    : (x) => edit(() => manual = x),
                              ),
                              action(
                                'Save frame',
                                available && v?['canSave'] == true
                                    ? () => send('export', {'image': true})
                                    : null,
                              ),
                              gap(14),
                              const Divider(color: line),
                              gap(10),
                              Text(
                                'Overworld diagnostics',
                                style: tx(13, color: sub),
                              ),
                              gap(10),
                              for (final repeat in [false, true]) ...[
                                action(
                                  repeat
                                      ? 'Check 10 transitions'
                                      : 'Open and close the guide',
                                  available && v?['world'] == true
                                      ? () => send('tour', {'repeat': repeat})
                                      : null,
                                ),
                                gap(8),
                              ],
                              action(
                                'Two touches',
                                available && v?['world'] == true
                                    ? () async {
                                        if (await confirm(
                                          'Check two touches?',
                                          'The character will take a short step, the camera will turn.',
                                          'Check',
                                        ))
                                          send('dual');
                                      }
                                    : null,
                              ),
                            ],
                          ],
                        ),
                      ),
                    gap(16),
                    action(
                      'Text only (.txt)',
                      logs.isEmpty ? null : () => send('export'),
                      icon: Icons.download_outlined,
                    ),
                    gap(14),
                    Text(
                      'If stuck, select Save log at the top. Review screenshots before sharing.',
                      style: tx(13, color: sub),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    ],
  );
  Widget reportPage() {
    final lines = report.trim().split('\n');
    return Column(
      children: [
        titleBar(
          'Reports',
          end: action(
            'Show in folder',
            file == null ? null : () => send('finder', {'file': file}),
            icon: Icons.folder_open,
            height: 36,
          ),
        ),
        gap(10),
        Expanded(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              SizedBox(
                width: 250,
                child: block(
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Session history',
                        style: tx(17, color: gold, weight: FontWeight.bold),
                      ),
                      gap(14),
                      Expanded(
                        child: ListView.builder(
                          itemCount: reports.length,
                          itemBuilder: (_, i) {
                            final f = reports[i];
                            final m = RegExp(
                              r'^(\d{4})-(\d\d)-(\d\d)_(\d\d)-(\d\d)-(\d\d)',
                            ).firstMatch(f);
                            return ListTile(
                              selected: file == f,
                              selectedTileColor: gold.withAlpha(26),
                              dense: true,
                              contentPadding: const EdgeInsets.symmetric(
                                horizontal: 7,
                              ),
                              leading: pic(
                                'reports',
                                22,
                                tint: file == f ? gold : sub,
                              ),
                              title: Text(
                                m == null
                                    ? f
                                    : '${m[3]}.${m[2]}.${m[1]}   ·   ${m[4]}:${m[5]}:${m[6]}',
                                style: tx(14, color: file == f ? gold : ivory),
                              ),
                              onTap: () => send('read', {'file': f}),
                            );
                          },
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              gap(18),
              Expanded(
                child: block(
                  report.isEmpty
                      ? Center(
                          child: Text(
                            'The results of the first session will appear here',
                            style: tx(17, color: sub),
                          ),
                        )
                      : SelectionArea(
                          child: SingleChildScrollView(
                            key: ValueKey(file),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.stretch,
                              children: [
                                Text(
                                  lines.first,
                                  style: tx(
                                    17,
                                    color: gold,
                                    weight: FontWeight.w700,
                                  ),
                                ),
                                gap(16),
                                for (final row in lines.skip(1))
                                  reportLine(row),
                              ],
                            ),
                          ),
                        ),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget receipt(String reward) {
    final details = reward.split(' × ');
    final item = itemLabels[details.first];
    if (item == null || details.length != 2)
      return Text(reward, style: tx(14, color: sub));
    return Tooltip(
      message: reward,
      child: Container(
        padding: const EdgeInsets.fromLTRB(5, 3, 9, 3),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(5),
          color: night.withAlpha(150),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            pic(item['icon'], 31),
            gap(5),
            Flexible(
              child: Text("${details.first}  × ${details.last}", style: tx(14)),
            ),
          ],
        ),
      ),
    );
  }

  Widget reportLine(String s) {
    final split = s.indexOf(' · ');
    if (split > 0 &&
        s.contains(' × ') &&
        (flags.values.contains(s.substring(0, split)) ||
            s.startsWith('Daily Training · '))) {
      final rewards = s.substring(split + 3).split(', ');
      return Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              s.substring(0, split),
              style: tx(14, color: gold, weight: FontWeight.w700),
            ),
            gap(7),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [for (final reward in rewards) receipt(reward)],
            ),
          ],
        ),
      );
    }
    final parts = s.split('  —  ');
    if (parts.length == 2) {
      final k =
          {
            for (final e in flags.entries) e.value: iconFor(e.key),
            'Daily Training': 'daily',
            'Login': 'train',
            'Express Supply Pass': 'item1',
            'Farming plan': 'farm',
          }[parts.first] ??
          'guide';
      return Container(
        padding: const EdgeInsets.symmetric(vertical: 8),
        decoration: const BoxDecoration(
          border: Border(bottom: BorderSide(color: line)),
        ),
        child: Row(
          children: [
            pic(k, 25, tint: k.startsWith('item') ? null : gold),
            gap(12),
            SizedBox(
              width: 135,
              child: Text(parts.first, style: tx(14, color: sub)),
            ),
            Expanded(child: Text(parts.last, style: tx(15))),
          ],
        ),
      );
    }
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Text(
        s,
        style: tx(
          14,
          color: s.startsWith('Stopped')
              ? const Color(0xffffb6ac)
              : s.startsWith('Victory')
              ? mint
              : sub,
        ),
      ),
    );
  }
}

class RemoteFrame extends StatefulWidget {
  final Json v;
  final bool enabled;
  final ValueChanged<Json> send;
  const RemoteFrame(
    this.v, {
    super.key,
    required this.enabled,
    required this.send,
  });
  @override
  State<RemoteFrame> createState() => _RemoteFrameState();
}

class _RemoteFrameState extends State<RemoteFrame> {
  List<int>? start;
  Duration? time;
  String? title;
  @override
  void didUpdateWidget(RemoteFrame old) {
    super.didUpdateWidget(old);
    if (!widget.enabled || widget.v['title'] != title) start = null;
  }

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (_, c) {
      List<int>? coords(Offset p) =>
          p.dx < 0 || p.dy < 0 || p.dx >= c.maxWidth || p.dy >= c.maxHeight
          ? null
          : [
              (p.dx * 1280 / c.maxWidth).floor(),
              (p.dy * 720 / c.maxHeight).floor(),
            ];
      return MouseRegion(
        cursor: widget.enabled
            ? SystemMouseCursors.precise
            : SystemMouseCursors.basic,
        child: Listener(
          onPointerDown: (e) {
            if (!widget.enabled) return;
            start = coords(e.localPosition);
            time = e.timeStamp;
            title = widget.v['title'];
          },
          onPointerCancel: (_) => start = null,
          onPointerUp: (e) {
            final end = coords(e.localPosition);
            if (widget.enabled &&
                start != null &&
                end != null &&
                title == widget.v['title'])
              widget.send({
                'a': start,
                'b': end,
                'duration': (e.timeStamp - time!).inMilliseconds / 1000,
                'ts': widget.v['ts'],
              });
            start = null;
          },
          child: Image.memory(
            widget.v['bytes'],
            gaplessPlayback: true,
            fit: BoxFit.fill,
          ),
        ),
      );
    },
  );
}
