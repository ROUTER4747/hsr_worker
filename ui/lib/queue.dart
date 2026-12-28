part of 'main.dart';

extension QueueView on DeskState {
  Future<void> changeTarget([int? index]) async {
    final old = index == null ? null : targets[index];
    Dungeon d = byId(old?['id'] ?? selected ?? catalog.first.id);
    int t = old?['team'] ?? team, n = old?['count'] ?? 1;
    String support = old?['support'] ?? '';
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, update) {
          return AlertDialog(
            backgroundColor: panel,
            title: Text(index == null ? 'Добавить цель' : 'Изменить цель'),
            content: SizedBox(
              width: 525,
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    segments(
                      types.values.toList(),
                      types.keys.toList().indexOf(d.kind),
                      (i) => update(() {
                        d = catalog.firstWhere(
                          (e) => e.kind == types.keys.elementAt(i),
                        );
                        n = 1;
                      }),
                    ),
                    gap(12),
                    DropdownButton<int>(
                      value: d.id,
                      isExpanded: true,
                      menuMaxHeight: 330,
                      items: [
                        for (final v in catalog.where((x) => x.kind == d.kind))
                          DropdownMenuItem(
                            value: v.id,
                            child: Row(
                              children: [
                                for (final l in v.loot) pic(l['icon'], 31),
                                gap(8),
                                Expanded(
                                  child: Text(
                                    '${v.name} · ${v.place}',
                                    overflow: TextOverflow.ellipsis,
                                    style: tx(14),
                                  ),
                                ),
                              ],
                            ),
                          ),
                      ],
                      onChanged: (v) => update(() => d = byId(v!)),
                    ),
                    for (final l in d.loot)
                      Text(l['ru'], style: tx(14, color: gold)),
                    gap(14),
                    Row(
                      children: [
                        Text(
                          d.kind == 'ornament'
                              ? 'Пресет из списка планарок'
                              : 'Отряд',
                        ),
                        const Spacer(),
                        stepper(t, 12, (v) => update(() => t = v), pad: true),
                      ],
                    ),
                    gap(10),
                    Row(
                      children: [
                        const Text('Прохождений в день'),
                        const Spacer(),
                        stepper(n, 540 ~/ d.price, (v) => update(() => n = v)),
                      ],
                    ),
                    gap(14),
                    if (d.kind != 'ornament') ...[
                      Text(
                        'Поддержка · нужен свободный слот',
                        style: tx(13, color: sub),
                      ),
                      DropdownButton<String>(
                        value: support,
                        menuMaxHeight: 280,
                        items: [
                          for (final v in {'', ...supports, support})
                            DropdownMenuItem(
                              value: v,
                              child: Text(v.isEmpty ? 'Без поддержки' : v),
                            ),
                        ],
                        onChanged: (v) => update(() => support = v!),
                      ),
                    ] else
                      const Text(
                        'Только обычная энергия · погружатели не расходуются',
                      ),
                    Text(
                      '${tier[d.kind]}  ·  $n × ${d.price} = ${n * d.price} энергии',
                      style: tx(15, color: gold),
                    ),
                  ],
                ),
              ),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(ctx, false),
                child: const Text('Отмена'),
              ),
              action('Готово', () => Navigator.pop(ctx, true), primary: true),
            ],
          );
        },
      ),
    );
    if (!mounted || ok != true) return;
    if (targets.indexWhere((v) => v['id'] == d.id && v != old) != -1) {
      notify('Эта цель уже есть в очереди');
      return;
    }
    final row = {
      'id': d.id,
      'team': t,
      'count': n,
      'support': d.kind == 'ornament' ? '' : support,
      'enabled': old?['enabled'] ?? true,
    };
    edit(() {
      if (index == null) {
        targets.add(row);
      } else {
        targets[index] = row;
      }
    });
  }

  Widget limit(String key, String label, int max) {
    return Expanded(
      child: TextFormField(
        initialValue: '${queue[key]}',
        keyboardType: TextInputType.number,
        inputFormatters: [
          FilteringTextInputFormatter.digitsOnly,
          LengthLimitingTextInputFormatter(3),
        ],
        decoration: InputDecoration(
          labelText: label,
          labelStyle: tx(13, color: sub),
          border: const OutlineInputBorder(),
          helperText: '0–$max',
          isDense: true,
        ),
        onChanged: (s) => edit(() => queue[key] = int.tryParse(s) ?? 0),
      ),
    );
  }

  bool fits(Json row) {
    final d = byId(row['id']);
    return row['enabled'] &&
        row['count'] > (usage[d.id.toString()] ?? 0) &&
        queue['session'] >= d.price &&
        queue['day'] - spent >= d.price &&
        300 - queue['keep'] >= d.price;
  }

  Widget queuePage() {
    final active = targets.any((t) => t['enabled']);
    final valid =
        queue['session'] <= 300 && queue['day'] <= 540 && queue['keep'] <= 300;
    final pay = canPay && valid && active && targets.any((row) => fits(row));
    return Column(
      children: [
        titleBar(
          'Очередь и лимиты',
          end: action(
            'Быстрый фарм',
            () => edit(() => advanced = false),
            icon: Icons.arrow_back,
            height: 36,
          ),
        ),
        gap(10),
        Expanded(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Expanded(
                child: block(
                  Column(
                    children: [
                      Row(
                        children: [
                          Text(
                            'Приоритет',
                            style: tx(17, weight: FontWeight.w700),
                          ),
                          const Spacer(),
                          action(
                            'Добавить цель',
                            targets.length >= 20 ? null : () => changeTarget(),
                            icon: Icons.add,
                            height: 35,
                          ),
                        ],
                      ),
                      gap(14),
                      Expanded(
                        child: targets.isEmpty
                            ? Center(
                                child: Text(
                                  'Добавь первое подземелье',
                                  style: tx(15, color: sub),
                                ),
                              )
                            : ListView.separated(
                                itemCount: targets.length,
                                separatorBuilder: (_, i) =>
                                    const Divider(color: line),
                                itemBuilder: (_, i) {
                                  final row = targets[i];
                                  final d = byId(row['id']);
                                  final n = math.max(
                                    0,
                                    (row['count'] as int) -
                                        (usage[d.id.toString()] as int? ?? 0),
                                  );
                                  void move(int delta) => edit(() {
                                    final current = targets.removeAt(i);
                                    targets.insert(i + delta, current);
                                  });
                                  return Column(
                                    children: [
                                      Row(
                                        children: [
                                          Checkbox(
                                            value: row['enabled'],
                                            onChanged: (v) =>
                                                edit(() => row['enabled'] = v),
                                          ),
                                          lootBox(
                                            d.loot.first,
                                            relic: d.loot.length == 2,
                                            size: 45,
                                          ),
                                          gap(12),
                                          Expanded(
                                            child: InkWell(
                                              onTap: () => changeTarget(i),
                                              child: Column(
                                                crossAxisAlignment:
                                                    CrossAxisAlignment.start,
                                                children: [
                                                  Text(
                                                    d.name,
                                                    style: tx(
                                                      16,
                                                      weight: FontWeight.bold,
                                                    ),
                                                  ),
                                                  Text(
                                                    d.place,
                                                    style: tx(13, color: sub),
                                                  ),
                                                  Text(
                                                    'Отряд ${two(row['team'])}   ·   Осталось $n/${row['count']}   ·   ${d.price} энергии',
                                                    style: tx(13, color: gold),
                                                  ),
                                                  if (row['support'] != '')
                                                    Text(
                                                      row['support'],
                                                      style: tx(13, color: sub),
                                                    ),
                                                ],
                                              ),
                                            ),
                                          ),
                                          IconButton(
                                            tooltip: 'Изменить',
                                            onPressed: () => changeTarget(i),
                                            icon: const Icon(
                                              Icons.edit_outlined,
                                              size: 19,
                                            ),
                                          ),
                                        ],
                                      ),
                                      Row(
                                        children: [
                                          TextButton(
                                            onPressed: pay && fits(row)
                                                ? () => launch(
                                                    collect: true,
                                                    cfg: queue,
                                                    only: d.id,
                                                  )
                                                : null,
                                            child: const Text('Запустить одну'),
                                          ),
                                          const Spacer(),
                                          IconButton(
                                            tooltip: 'Выше',
                                            onPressed: i > 0
                                                ? () => move(-1)
                                                : null,
                                            icon: const Icon(
                                              Icons.arrow_upward,
                                              size: 18,
                                            ),
                                          ),
                                          IconButton(
                                            tooltip: 'Ниже',
                                            onPressed: i + 1 < targets.length
                                                ? () => move(1)
                                                : null,
                                            icon: const Icon(
                                              Icons.arrow_downward,
                                              size: 18,
                                            ),
                                          ),
                                          IconButton(
                                            tooltip: 'Убрать из очереди',
                                            onPressed: () =>
                                                edit(() => targets.removeAt(i)),
                                            icon: const Icon(
                                              Icons.delete_outline,
                                              size: 19,
                                            ),
                                          ),
                                        ],
                                      ),
                                    ],
                                  );
                                },
                              ),
                      ),
                    ],
                  ),
                ),
              ),
              gap(18),
              SizedBox(
                width: 380,
                child: block(
                  ListView(
                    children: [
                      Text(
                        'Расход энергии',
                        style: tx(19, weight: FontWeight.bold),
                      ),
                      gap(15),
                      segments(
                        ['По плану', 'До 500'],
                        queue['mode'] == 'daily' ? 1 : 0,
                        (v) => edit(
                          () => queue['mode'] = v == 1 ? 'daily' : 'queue',
                        ),
                      ),
                      gap(10),
                      Text(
                        queue['mode'] == 'daily'
                            ? 'После 500 очков тренировки бои прекратятся.'
                            : 'Все активные цели в пределах лимитов, даже после 500 очков.',
                        style: tx(14, color: sub),
                      ),
                      gap(23),
                      Row(
                        children: [
                          limit('session', 'За сеанс', 300),
                          gap(9),
                          limit('day', 'За день', 540),
                          gap(9),
                          limit('keep', 'Оставить', 300),
                        ],
                      ),
                      gap(12),
                      Text(
                        'Сегодня учтено $spent энергии',
                        style: tx(15, color: gold),
                      ),
                      gap(6),
                      Text(
                        !valid
                            ? 'Исправь значения лимитов.'
                            : pending.isNotEmpty
                            ? 'В настройках есть незавершённый бой.'
                            : 'Нулевой лимит отключает бои. Сложность всегда максимальная. Запуск без запроса.',
                        style: tx(14, color: sub),
                      ),
                      gap(22),
                      action(
                        'Сохранить очередь',
                        valid && loaded && !busy
                            ? () => send('save', {'config': queue})
                            : null,
                      ),
                      gap(9),
                      action(
                        'Проверить без трат',
                        active && available && valid
                            ? () => launch(cfg: queue)
                            : null,
                      ),
                      gap(9),
                      action(
                        'Запустить очередь',
                        pay ? () => launch(collect: true, cfg: queue) : null,
                        primary: true,
                        icon: Icons.play_arrow_rounded,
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
  }
}
