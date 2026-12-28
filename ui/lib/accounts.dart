part of 'main.dart';

extension Accounts on DeskState {
  String profileTitle(Json p) =>
      'Profile ${profiles.indexOf(p) + 1}  ·  …${p['suffix']}';
  String planLabel(Json? cfg) {
    if (cfg == null) return 'Rewards only';
    if (cfg['targets'] != null)
      return "${cfg['mode'] == 'daily' ? 'Up to 500' : 'In order'}  ·  ${(cfg['targets'] as List).where((t) => t['enabled'] == true).length} targets\nSession ${cfg['session']}  ·  Daily ${cfg['day']}  ·  Keep ${cfg['keep']}";
    final d = byId(cfg['id']);
    return "${d.name}  ·  ${d.place}\nTeam ${two(cfg['team'])}  ·  ${cfg['mode'] == 'all' ? 'All power' : '${cfg["count"]} runs × ${d.price} power'}";
  }

  Future<void> editProfile(Json p) async {
    final old = p['settings'];
    final chosen = Set<String>.from(old?['tasks'] ?? tasks);
    final Json? cfg = old?['config'];
    var mode = cfg == null
        ? 'off'
        : cfg.containsKey('targets')
        ? 'queue'
        : cfg['mode'];
    Dungeon? dungeon = cfg?['id'] == null ? target : byId(cfg!['id']);
    int squad = cfg?['team'] ?? team, n = cfg?['count'] ?? 1;
    String filter = '';
    Json? batch = mode == 'queue' ? cfg : null;
    final reply = await showDialog<Json>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, update) {
          final d = dungeon;
          final list = catalog
              .where((v) => v.search.contains(filter.toLowerCase()))
              .toList();
          final single = mode == 'runs' || mode == 'all';
          final valid = single
              ? d != null
              : mode == 'off'
              ? chosen.isNotEmpty
              : batch != null &&
                    (batch!['mode'] != 'daily' || chosen.contains('daily'));
          Widget step(
            String label,
            int value,
            int max,
            ValueChanged<int> set,
          ) => Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(label, style: tx(14)),
              IconButton(
                onPressed: value > 1
                    ? () => update(() => set(value - 1))
                    : null,
                icon: const Icon(Icons.remove),
              ),
              Text(two(value)),
              IconButton(
                onPressed: value < max
                    ? () => update(() => set(value + 1))
                    : null,
                icon: const Icon(Icons.add),
              ),
            ],
          );
          return AlertDialog(
            backgroundColor: panel,
            title: Row(
              children: [
                pic('team', 26, tint: gold),
                gap(12),
                Text(profileTitle(p), style: tx(21, weight: FontWeight.bold)),
              ],
            ),
            contentPadding: const EdgeInsets.fromLTRB(24, 16, 24, 8),
            actionsPadding: const EdgeInsets.fromLTRB(24, 8, 24, 18),
            content: SizedBox(
              width: 672,
              child: SingleChildScrollView(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Farming', style: tx(16, color: gold)),
                    gap(8),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        for (final x in {
                          'off': 'Rewards only',
                          'all': 'All power',
                          'runs': 'Set runs',
                          'queue': 'Queue',
                        }.entries)
                          ChoiceChip(
                            showCheckmark: false,
                            visualDensity: VisualDensity.compact,
                            avatar: Icon(
                              const {
                                'off': Icons.redeem,
                                'all': Icons.bolt,
                                'runs': Icons.repeat,
                                'queue': Icons.format_list_numbered,
                              }[x.key],
                              size: 18,
                              color: mode == x.key ? ink : gold,
                            ),
                            selectedColor: gold,
                            labelStyle: tx(
                              14,
                              color: mode == x.key ? ink : ivory,
                            ),
                            label: Text(x.value),
                            selected: mode == x.key,
                            onSelected: (_) => update(() => mode = x.key),
                          ),
                      ],
                    ),
                    if (single) ...[
                      gap(10),
                      Text(
                        d == null
                            ? 'Select a target'
                            : '${d.name}  ·  ${d.place}  ·  ${d.price} power',
                        style: tx(15, color: mint),
                      ),
                      TextField(
                        onChanged: (v) => update(() => filter = v.trim()),
                        decoration: const InputDecoration(
                          hintText: 'Search targets or drops',
                          prefixIcon: Icon(Icons.search),
                        ),
                      ),
                      SizedBox(
                        height: 126,
                        child: ListView(
                          children: [
                            for (final item in list)
                              ListTile(
                                dense: true,
                                minTileHeight: 42,
                                leading: pic(item.loot.first['icon'], 28),
                                title: Text(item.name),
                                trailing: Text(
                                  item.place,
                                  style: tx(12, color: sub),
                                ),
                                selected: item == d,
                                onTap: () => update(() {
                                  dungeon = item;
                                  n = 1;
                                }),
                              ),
                            if (list.isEmpty) const Text('No matching targets'),
                          ],
                        ),
                      ),
                      gap(10),
                      Wrap(
                        spacing: 24,
                        children: [
                          step(
                            d?.kind == 'ornament' ? 'Preset' : 'Team',
                            squad,
                            12,
                            (v) => squad = v,
                          ),
                          if (mode == 'runs')
                            step(
                              'Runs',
                              n,
                              d == null ? 1 : 300 ~/ d.price,
                              (v) => n = v,
                            ),
                        ],
                      ),
                      if (d != null)
                        Text(
                          mode == 'all'
                              ? 'All regular power · No refills'
                              : 'Up to ${d.price * n} regular power.',
                          style: tx(14, color: gold),
                        ),
                    ],
                    if (mode == 'queue') ...[
                      gap(10),
                      Text('Farm → Queue & limits', style: tx(14, color: sub)),
                      TextButton(
                        onPressed: targets.any((t) => t['enabled'] == true)
                            ? () => update(() {
                                batch = jsonDecode(jsonEncode(queue));
                                if (batch!['mode'] == 'daily')
                                  chosen.add('daily');
                              })
                            : null,
                        child: const Text('Copy current queue'),
                      ),
                      if (batch != null) ...[
                        Text(planLabel(batch), style: tx(14, color: mint)),
                        for (final t in batch!['targets'])
                          if (t['enabled'] == true)
                            Text(
                              "${byId(t['id']).name} · Team ${two(t['team'])} × ${t['count']}",
                              style: tx(14),
                            ),
                      ] else
                        const Text('No queue selected'),
                    ],
                    const Divider(height: 28, color: line),
                    Row(
                      children: [
                        Text('Rewards', style: tx(16, color: gold)),
                        gap(10),
                        Text(
                          '${chosen.length}/${flags.length}',
                          style: tx(13, color: sub),
                        ),
                        const Spacer(),
                        TextButton(
                          onPressed: () => update(() {
                            if (chosen.length == flags.length) {
                              chosen.clear();
                            } else {
                              chosen.addAll(flags.keys);
                            }
                          }),
                          child: Text(
                            chosen.length == flags.length
                                ? 'Clear all'
                                : 'Select all',
                          ),
                        ),
                      ],
                    ),
                    gap(6),
                    LayoutBuilder(
                      builder: (ctx, c) => Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: [
                          for (final e in flags.entries)
                            SizedBox(
                              width: (c.maxWidth - 16) / 3,
                              height: 46,
                              child: Material(
                                color: chosen.contains(e.key)
                                    ? gold.withAlpha(24)
                                    : night.withAlpha(125),
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(9),
                                  side: BorderSide(
                                    color: chosen.contains(e.key)
                                        ? gold.withAlpha(155)
                                        : line,
                                  ),
                                ),
                                child: InkWell(
                                  borderRadius: BorderRadius.circular(9),
                                  onTap: () => update(() {
                                    if (!chosen.remove(e.key))
                                      chosen.add(e.key);
                                  }),
                                  child: Padding(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 10,
                                    ),
                                    child: Row(
                                      children: [
                                        rewardGlyph(e.key, 24),
                                        gap(8),
                                        Expanded(
                                          child: Text(
                                            e.value,
                                            style: tx(
                                              13,
                                              color: chosen.contains(e.key)
                                                  ? ivory
                                                  : sub,
                                            ),
                                            maxLines: 2,
                                          ),
                                        ),
                                        if (chosen.contains(e.key))
                                          const Icon(
                                            Icons.check,
                                            size: 16,
                                            color: gold,
                                          ),
                                      ],
                                    ),
                                  ),
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                    if (mode == 'queue' &&
                        batch?['mode'] == 'daily' &&
                        !chosen.contains('daily'))
                      const Text('Up to 500 requires Daily Training.'),
                  ],
                ),
              ),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(ctx),
                child: const Text('Cancel'),
              ),
              action(
                'Save plan',
                valid
                    ? () => Navigator.pop(ctx, {
                        'key': p['key'],
                        'tasks': chosen.toList(),
                        'config': single
                            ? {
                                'id': d!.id,
                                'mode': mode,
                                'team': squad,
                                'count': n,
                              }
                            : mode == 'queue'
                            ? batch
                            : null,
                      })
                    : null,
                primary: true,
              ),
            ],
          );
        },
      ),
    );
    if (reply != null && mounted) send('saveProfile', reply);
  }

  Widget rewardGlyph(String key, double size) => Tooltip(
    message: flags[key]!,
    child: key == 'achievements'
        ? Icon(Icons.emoji_events_outlined, color: gold, size: size)
        : pic(
            iconFor(key),
            size,
            tint: ['energy', 'monthly'].contains(key) ? null : ivory,
          ),
  );

  Future<void> scan() async {
    int? count = math.max(1, profiles.length);
    final result = await showDialog<int>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, update) => AlertDialog(
          backgroundColor: panel,
          title: const Text('Scan saved logins'),
          content: SizedBox(
            width: 380,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Enter the total saved on this phone. HSR will sign in to each Europe account without starting battles.',
                  style: tx(14, color: sub),
                ),
                gap(18),
                TextFormField(
                  initialValue: '$count',
                  keyboardType: TextInputType.number,
                  inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                  decoration: const InputDecoration(
                    labelText: 'Account count',
                    prefixIcon: Icon(Icons.people_alt_outlined),
                    border: OutlineInputBorder(),
                  ),
                  onChanged: (v) => update(() => count = int.tryParse(v)),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Cancel'),
            ),
            action(
              'Scan',
              (count ?? 0) > 0 ? () => Navigator.pop(ctx, count) : null,
              primary: true,
            ),
          ],
        ),
      ),
    );
    if (result == null || !mounted || !available) return;
    edit(() => starting = true);
    send('group', {'action': 'detect', 'count': result, 'close': closeGame});
  }

  Widget accountCard(Json p) {
    final Json? settings = p['settings'], cfg = settings?['config'];
    final d = cfg?['id'] == null ? null : byId(cfg!['id']);
    final active = !excluded.contains(p['key']);
    final ready = settings != null;
    final color = active ? gold : sub;
    final rewards = List<String>.from(settings?['tasks'] ?? []);
    return block(
      Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              CircleAvatar(
                radius: 20,
                backgroundColor: color.withAlpha(26),
                child: Text(
                  two(profiles.indexOf(p) + 1),
                  style: tx(17, color: color, weight: FontWeight.bold),
                ),
              ),
              gap(12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Text(
                          'UID …${p['suffix']}',
                          style: tx(18, weight: FontWeight.bold),
                        ),
                        if (p['linked'] == true) ...[
                          gap(8),
                          const Tooltip(
                            message: 'Linked for single farming',
                            child: Icon(Icons.link, size: 18, color: mint),
                          ),
                        ],
                      ],
                    ),
                    gap(3),
                    Text(
                      "Europe   ·   ${p['spent']} spent today",
                      style: tx(13, color: sub),
                    ),
                  ],
                ),
              ),
              Tooltip(
                message: 'Include in run',
                child: Checkbox(
                  value: active,
                  onChanged: busy || starting
                      ? null
                      : (v) => edit(() {
                          if (v == true) {
                            excluded.remove(p['key']);
                          } else {
                            excluded.add(p['key']);
                          }
                        }),
                ),
              ),
            ],
          ),
          const Divider(color: line, height: 26),
          Row(
            children: [
              Container(
                width: 50,
                height: 50,
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: night.withAlpha(155),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: d != null
                    ? pic(d.loot.first['icon'], 42)
                    : Icon(
                        !ready
                            ? Icons.add_task
                            : cfg == null
                            ? Icons.redeem
                            : Icons.format_list_numbered,
                        color: color,
                        size: 26,
                      ),
              ),
              gap(12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      !ready
                          ? 'No plan yet'
                          : d?.name ?? (cfg == null ? 'Rewards only' : 'Queue'),
                      style: tx(16, color: color, weight: FontWeight.bold),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    gap(5),
                    Text(
                      !ready
                          ? 'Choose targets and rewards'
                          : d != null
                          ? "Team ${two(cfg!['team'])}   ·   ${cfg['mode'] == 'all' ? 'All power' : '${cfg["count"]} × ${d.price} power'}"
                          : cfg == null
                          ? 'No power cost'
                          : planLabel(cfg).split('\n').first,
                      style: tx(13, color: sub),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],
                ),
              ),
            ],
          ),
          gap(14),
          SizedBox(
            height: 28,
            child: rewards.isEmpty
                ? Align(
                    alignment: Alignment.centerLeft,
                    child: Text(
                      ready ? 'No rewards selected' : '',
                      style: tx(13, color: sub),
                    ),
                  )
                : FittedBox(
                    alignment: Alignment.centerLeft,
                    fit: BoxFit.scaleDown,
                    child: Row(
                      children: [
                        for (final k in rewards) ...[
                          rewardGlyph(k, 25),
                          gap(9),
                        ],
                      ],
                    ),
                  ),
          ),
          const Spacer(),
          action(
            ready ? 'Edit plan' : 'Set up plan',
            busy || starting ? null : () => editProfile(p),
            height: 38,
            icon: ready ? Icons.tune : Icons.add,
          ),
        ],
      ),
      padding: const EdgeInsets.all(18),
    );
  }

  Widget accountsPage() {
    final chosen = profiles.where((p) => !excluded.contains(p['key'])).toList();
    final ready =
        chosen.isNotEmpty && chosen.every((p) => p['settings'] != null);
    final all = chosen.length == profiles.length;
    final paid = chosen.any((p) => p['settings']?['config'] != null);
    void run(String kind) {
      if (!available || !ready) return;
      edit(() => starting = true);
      send('group', {
        'action': kind,
        'keys': chosen.map((p) => p['key']).toList(),
        'close': closeGame,
      });
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        titleBar(
          'Accounts',
          end: Row(
            children: [
              if (profiles.isNotEmpty)
                TextButton(
                  onPressed: busy || starting
                      ? null
                      : () => edit(() {
                          excluded.clear();
                          if (all)
                            excluded.addAll(
                              profiles.map((p) => p['key'] as String),
                            );
                        }),
                  child: Text(all ? 'Clear all' : 'Select all'),
                ),
              gap(12),
              action(
                'Scan accounts',
                available ? scan : null,
                icon: Icons.sync,
                height: 38,
              ),
            ],
          ),
        ),
        gap(14),
        Expanded(
          child: profiles.isEmpty
              ? block(
                  Center(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        pic('team', 58, tint: gold),
                        gap(18),
                        Text('Scan saved Europe accounts', style: tx(22)),
                        gap(10),
                        Text(
                          'Connect an unlocked Android phone over USB.',
                          style: tx(15, color: sub),
                        ),
                      ],
                    ),
                  ),
                )
              : LayoutBuilder(
                  builder: (ctx, c) => GridView.builder(
                    padding: const EdgeInsets.only(right: 6, bottom: 6),
                    gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                      crossAxisCount: math.max(1, (c.maxWidth / 370).floor()),
                      mainAxisExtent: 256,
                      crossAxisSpacing: 18,
                      mainAxisSpacing: 18,
                    ),
                    itemCount: profiles.length,
                    itemBuilder: (_, i) => accountCard(profiles[i]),
                  ),
                ),
        ),
        gap(12),
        const Divider(color: line, height: 1),
        gap(14),
        Row(
          children: [
            pic('team', 22, tint: mint),
            gap(10),
            Text(
              '${chosen.length} / ${profiles.length}',
              style: tx(16, color: mint),
            ),
            gap(18),
            Expanded(
              child: Text(
                !ready
                    ? 'Select accounts with saved plans'
                    : paid && pending.isNotEmpty
                    ? 'Review pending battle in Settings'
                    : paid
                    ? 'Uses regular power per plan'
                    : 'No power cost',
                style: tx(14, color: sub),
              ),
            ),
            gap(12),
            action(
              'Check',
              ready && available ? () => run('check') : null,
              icon: Icons.fact_check_outlined,
            ),
            gap(10),
            action(
              all ? 'Run all' : 'Run selected',
              ready && available && (!paid || pending.isEmpty)
                  ? () => run('collect')
                  : null,
              primary: true,
              icon: Icons.play_arrow_rounded,
            ),
          ],
        ),
      ],
    );
  }
}
