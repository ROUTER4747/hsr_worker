part of 'main.dart';

extension Console on DeskState {
  Future<void> settings() async {
    final r = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: panel,
        title: const Text('Подключение и профиль'),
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
                  'Разблокируй телефон и разреши отладку по USB. В игре нужны английский текст и сервер Europe. Экран игры появится на Mac.',
                  style: tx(15, color: sub),
                ),
                gap(14),
                const Divider(color: line),
                gap(8),
                Text(
                  bound
                      ? 'Профиль привязан'
                      : 'Профиль привяжется при первом бое',
                  style: tx(16),
                ),
                gap(6),
                Text(
                  'За игровой день учтено $spent энергии. Обновление в 06:00 по Минску.',
                  style: tx(14, color: sub),
                ),
                for (final row in pending) ...[
                  gap(12),
                  Text(
                    '${row[1]} · ${byId(row[2]).name} · × ${row[3]}\nДо боя ${row[5]}, в журнале отложено ${row[4]} энергии.',
                    style: tx(14, color: gold),
                  ),
                  TextButton(
                    onPressed: busy ? null : () => Navigator.pop(ctx, row[0]),
                    child: const Text('Проверить незавершённый бой'),
                  ),
                ],
                if (bound && pending.isEmpty)
                  TextButton(
                    onPressed: busy ? null : () => Navigator.pop(ctx, 'unbind'),
                    child: const Text('Отвязать профиль'),
                  ),
                const Divider(color: line),
                gap(8),
                Text(
                  'HSR Worker   •   0.6.5   /   macOS',
                  style: tx(13, color: sub),
                ),
                gap(4),
                Text(
                  'Игровые изображения © HoYoverse · StarRailRes',
                  style: tx(13, color: sub),
                ),
              ],
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Закрыть'),
          ),
        ],
      ),
    );
    if (!mounted || r == null) return;
    if (r == 'unbind') {
      if (await confirm(
        'Отвязать профиль?',
        'Следующий бой привяжет проверенный аккаунт. История и дневные лимиты сохранятся.',
        'Отвязать',
      ))
        send('unbind');
    } else if (await confirm(
      'Бой завершён?',
      'Сначала проверь результат в игре. Вся стоимость серии останется в расходах дня.',
      'Закрыть запись',
    )) {
      send('ack', {'key': r});
    }
  }

  Widget rewardPage() => Column(
    children: [
      titleBar(
        'Награды',
        end: Text('Без расхода энергии', style: tx(14, color: mint)),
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
                          'Разделы игры',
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
                                ? 'Снять все'
                                : 'Выбрать все',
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
                            'Выбрано  ${tasks.length} из ${flags.length}',
                            style: tx(20, color: gold, weight: FontWeight.bold),
                          ),
                          gap(10),
                          Text(
                            'Эти разделы учитываются и при фарме. Тренировка и энергия при фарме проверяются всегда.',
                            style: tx(14, color: sub),
                          ),
                          SwitchListTile(
                            contentPadding: EdgeInsets.zero,
                            value: closeGame,
                            onChanged: busy
                                ? null
                                : (v) => edit(() => closeGame = v),
                            title: Text(
                              'Закрыть игру после успеха',
                              style: tx(15),
                            ),
                          ),
                          if (device.isEmpty) ...[
                            Text(usbHint, style: tx(13, color: gold)),
                            gap(7),
                          ],
                          Row(
                            children: [
                              Expanded(
                                child: action(
                                  'Только проверить',
                                  available && tasks.isNotEmpty
                                      ? () => launch()
                                      : null,
                                ),
                              ),
                              gap(8),
                              Expanded(
                                child: action(
                                  'Собрать награды',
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
        'Экран игры',
        end: live
            ? action(
                stopping ? 'Завершение…' : 'Завершить  ·  Esc',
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
                                        live ? 'Ожидаю кадр…' : 'Нет сеанса',
                                        style: tx(26, weight: FontWeight.bold),
                                      ),
                                      gap(8),
                                      SizedBox(
                                        width: 285,
                                        child: Text(
                                          live
                                              ? 'Телефон должен оставаться разблокированным.'
                                              : device.isEmpty
                                              ? usbHint
                                              : 'Запусти фарм, сбор наград или открой игру вручную.',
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
                                    Text('Состав', style: tx(14, color: gold)),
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
                          ? 'Пауза ввода. Бой в игре может продолжаться.'
                          : stage.isNotEmpty
                          ? stage
                          : status.isEmpty
                          ? 'Экран игры доступен только на Mac.'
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
                            if (mounted) notify('Строка скопирована');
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
                                ? 'Выполнение'
                                : 'Управление'
                          : 'Ручной режим',
                      style: tx(19, weight: FontWeight.bold),
                    ),
                    gap(12),
                    if (!live)
                      action(
                        'Открыть HSR',
                        available ? () => launch(hand: true) : null,
                        primary: true,
                        icon: Icons.play_arrow_rounded,
                      ),
                    if (auto) ...[
                      action(
                        paused ? 'Продолжить' : 'Пауза',
                        stopping ? null : () => send('pause'),
                        primary: true,
                        icon: paused
                            ? Icons.play_arrow_rounded
                            : Icons.pause_rounded,
                      ),
                      gap(9),
                      if (farming)
                        action(
                          after
                              ? 'Остановка запрошена'
                              : 'Остановить после серии',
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
                              v?['title'] ?? 'Подключение…',
                              style: tx(15, color: mint),
                            ),
                            gap(4),
                            if (v != null)
                              Text(
                                "Кадр ${v['seq']}  ·  ${v['age']} мс",
                                style: tx(13, color: sub),
                              ),
                            if (!auto) ...[
                              SwitchListTile(
                                contentPadding: EdgeInsets.zero,
                                title: Text('Ввод мышью', style: tx(14)),
                                value: manual,
                                onChanged: busy || stopping || v == null
                                    ? null
                                    : (x) => edit(() => manual = x),
                              ),
                              action(
                                'Сохранить кадр',
                                available && v?['canSave'] == true
                                    ? () => send('export', {'image': true})
                                    : null,
                              ),
                              gap(14),
                              const Divider(color: line),
                              gap(10),
                              Text(
                                'Диагностика в открытом мире',
                                style: tx(13, color: sub),
                              ),
                              gap(10),
                              for (final repeat in [false, true]) ...[
                                action(
                                  repeat
                                      ? 'Проверить 10 переходов'
                                      : 'Открыть и закрыть гид',
                                  available && v?['world'] == true
                                      ? () => send('tour', {'repeat': repeat})
                                      : null,
                                ),
                                gap(8),
                              ],
                              action(
                                'Два касания',
                                available && v?['world'] == true
                                    ? () async {
                                        if (await confirm(
                                          'Проверить два касания?',
                                          'Персонаж сделает короткий шаг, камера повернётся. Нужна безопасная зона.',
                                          'Проверить',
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
                      'Только текст (.txt)',
                      logs.isEmpty ? null : () => send('export'),
                      icon: Icons.download_outlined,
                    ),
                    gap(14),
                    Text(
                      'При зависании нажми «Сохранить лог» вверху окна. Проверь кадры перед отправкой.',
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
          'Отчёты',
          end: action(
            'Показать в Finder',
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
                        'История сеансов',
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
                            'Здесь появятся итоги первого сеанса',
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
              child: Text("${item['ru']}  × ${details.last}", style: tx(14)),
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
            s.startsWith('Тренировка · '))) {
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
            'Тренировка': 'daily',
            'Вход': 'train',
            'Подписка': 'item1',
            'План фарма': 'farm',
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
          color: s.startsWith('Остановка')
              ? const Color(0xffffb6ac)
              : s.startsWith('Победа')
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
