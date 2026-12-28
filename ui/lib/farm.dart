part of 'main.dart';

extension FarmView on DeskState {
  Widget farmPage() => LayoutBuilder(
    builder: (ctx, c) {
      final compact = c.maxHeight < 610;
      final w = c.maxWidth;
      final items = catalog
          .where(
            (e) =>
                e.kind == kind &&
                e.search.contains(
                  query.trim().toLowerCase().replaceAll('ё', 'е'),
                ),
          )
          .toList();
      final d = items.contains(target) ? target : null;
      return Column(
        children: [
          titleBar(
            'План фарма',
            end: Row(
              children: [
                action(
                  'Очередь и лимиты',
                  () => edit(() => advanced = true),
                  icon: Icons.format_list_numbered_rounded,
                  height: 36,
                ),
              ],
            ),
          ),
          gap(compact ? 6 : 14),
          Expanded(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Expanded(
                  child: Column(
                    children: [
                      segments(
                        types.values.toList(),
                        types.keys.toList().indexOf(kind),
                        (i) {
                          edit(() {
                            kind = types.keys.elementAt(i);
                            selected = picks[kind];
                            query = '';
                            search.clear();
                            count = count.clamp(1, 300 ~/ fees[kind]!);
                          });
                        },
                        images: const [
                          'set133',
                          'set329',
                          'item2',
                          'item110233',
                          'item110443',
                        ],
                      ),
                      gap(12),
                      SizedBox(
                        height: 42,
                        child: TextField(
                          controller: search,
                          onChanged: (s) => edit(() => query = s),
                          style: tx(15),
                          decoration: InputDecoration(
                            filled: true,
                            fillColor: const Color(0x99101524),
                            contentPadding: const EdgeInsets.symmetric(
                              horizontal: 14,
                              vertical: 8,
                            ),
                            prefixIcon: const Icon(
                              Icons.search_rounded,
                              color: sub,
                              size: 22,
                            ),
                            hintText: kind == 'ornament'
                                ? 'Найти комплект или противника'
                                : kind == 'cave'
                                ? 'Найти комплект, пещеру или локацию'
                                : 'Найти материал, подземелье или локацию',
                            hintStyle: tx(14, color: sub),
                            border: OutlineInputBorder(
                              borderRadius: BorderRadius.circular(6),
                              borderSide: BorderSide.none,
                            ),
                            suffixIcon: query.isEmpty
                                ? null
                                : IconButton(
                                    tooltip: 'Очистить',
                                    onPressed: () => edit(() {
                                      query = '';
                                      search.clear();
                                    }),
                                    icon: const Icon(Icons.close, size: 18),
                                  ),
                          ),
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.symmetric(
                          vertical: 11,
                          horizontal: 3,
                        ),
                        child: Row(
                          children: [
                            Expanded(
                              child: FittedBox(
                                fit: BoxFit.scaleDown,
                                alignment: Alignment.centerLeft,
                                child: Text(
                                  full[kind]!,
                                  style: tx(
                                    14,
                                    color: gold,
                                    weight: FontWeight.bold,
                                  ),
                                ),
                              ),
                            ),
                            gap(9),
                            Text('${items.length}', style: tx(13, color: sub)),
                            gap(18),
                            pic('item11', 20),
                            gap(5),
                            Text(
                              '${fees[kind]} за прохождение',
                              style: tx(13, color: sub),
                            ),
                          ],
                        ),
                      ),
                      Expanded(
                        child: items.isEmpty
                            ? Center(
                                child: Column(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    Text('Ничего не найдено', style: tx(18)),
                                    TextButton(
                                      onPressed: () => edit(() {
                                        search.clear();
                                        query = '';
                                      }),
                                      child: const Text('Сбросить поиск'),
                                    ),
                                  ],
                                ),
                              )
                            : ListView.separated(
                                key: PageStorageKey('list-$kind-$query'),
                                padding: const EdgeInsets.only(right: 8),
                                itemCount: items.length,
                                separatorBuilder: (_, i) => gap(7),
                                itemBuilder: (_, i) =>
                                    dungeonRow(items[i], w < 1070),
                              ),
                      ),
                    ],
                  ),
                ),
                gap(w < 1100 ? 16 : 24),
                SizedBox(
                  width: (w * .38).clamp(380, 490),
                  child: block(
                    Column(
                      children: [
                        SizedBox(
                          height: compact
                              ? 105
                              : (c.maxHeight * .254).clamp(126, 182),
                          child: Stack(
                            fit: StackFit.expand,
                            children: [
                              art('hero8002'),
                              Positioned(
                                left: 20,
                                top: 15,
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Row(
                                      children: [
                                        diamond(size: 6),
                                        gap(8),
                                        Text(
                                          'ВЫБРАННАЯ ЦЕЛЬ',
                                          style: tx(
                                            11,
                                            color: gold,
                                            weight: FontWeight.bold,
                                            spacing: 1.3,
                                          ),
                                        ),
                                      ],
                                    ),
                                    gap(compact ? 5 : 12),
                                    SizedBox(
                                      width: 228,
                                      child: Text(
                                        d?.name ?? 'Выбери подземелье',
                                        style: tx(
                                          compact ? 18 : 22,
                                          weight: FontWeight.w700,
                                        ),
                                        maxLines: 2,
                                        overflow: TextOverflow.ellipsis,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              if (d != null)
                                Positioned(
                                  left: 18,
                                  right: 10,
                                  bottom: 9,
                                  child: Row(
                                    children: [
                                      const Icon(
                                        Icons.place_outlined,
                                        color: gold,
                                        size: 16,
                                      ),
                                      gap(5),
                                      Expanded(
                                        child: Text(
                                          d.place,
                                          style: tx(13),
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                            ],
                          ),
                        ),
                        Expanded(
                          child: Container(
                            color: ivory,
                            child: LayoutBuilder(
                              builder: (_, box) {
                                final short = box.maxHeight < 425;
                                final space = short ? 6.0 : 12.0;
                                final price = fees[kind]!;
                                final max = 300 ~/ price;
                                return Padding(
                                  padding: EdgeInsets.symmetric(
                                    horizontal: 20,
                                    vertical: short ? 9 : 16,
                                  ),
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.stretch,
                                    children: [
                                      Row(
                                        children: [
                                          pic('team', 24, tint: ink),
                                          gap(8),
                                          Text(
                                            kind == 'ornament'
                                                ? 'Пресет'
                                                : 'Отряд',
                                            style: tx(
                                              16,
                                              color: ink,
                                              weight: FontWeight.bold,
                                            ),
                                          ),
                                          gap(12),
                                          stepper(
                                            team,
                                            12,
                                            (v) => edit(() => team = v),
                                            light: true,
                                            pad: true,
                                          ),
                                          Expanded(
                                            child: Align(
                                              alignment: Alignment.centerRight,
                                              child: FittedBox(
                                                fit: BoxFit.scaleDown,
                                                child: Tooltip(
                                                  message:
                                                      'Всегда максимальная сложность',
                                                  child: Row(
                                                    children: [
                                                      pic(
                                                        'sword',
                                                        22,
                                                        tint: dim,
                                                      ),
                                                      gap(3),
                                                      Text(
                                                        'Макс. ${tier[kind]}',
                                                        style: tx(
                                                          14,
                                                          color: dim,
                                                          weight:
                                                              FontWeight.bold,
                                                        ),
                                                      ),
                                                    ],
                                                  ),
                                                ),
                                              ),
                                            ),
                                          ),
                                        ],
                                      ),
                                      gap(space + 2),
                                      segments(
                                        ['Вся энергия', 'По количеству'],
                                        runs ? 1 : 0,
                                        (v) => edit(() => runs = v == 1),
                                        light: true,
                                      ),
                                      gap(space),
                                      if (runs)
                                        Row(
                                          children: [
                                            Text(
                                              'Прохождения',
                                              style: tx(14, color: ink),
                                            ),
                                            const Spacer(),
                                            stepper(
                                              count,
                                              max,
                                              (v) => edit(() => count = v),
                                              light: true,
                                            ),
                                          ],
                                        ),
                                      if (!runs)
                                        Text(
                                          kind == 'ornament'
                                              ? 'Свой пресет · без погружателей'
                                              : 'Только обычная энергия, без пополнения',
                                          style: tx(14, color: dim),
                                        ),
                                      gap(space),
                                      const Divider(
                                        color: Colors.black12,
                                        height: 1,
                                      ),
                                      gap(space),
                                      Text(
                                        'Баланс проверим в игре перед боем',
                                        style: tx(13, color: dim),
                                      ),
                                      gap(4),
                                      Row(
                                        children: [
                                          pic('item11', 29),
                                          gap(7),
                                          Expanded(
                                            child: FittedBox(
                                              alignment: Alignment.centerLeft,
                                              fit: BoxFit.scaleDown,
                                              child: Text(
                                                d == null
                                                    ? 'Выбери цель'
                                                    : runs
                                                    ? 'До $count × $price = ${count * price}'
                                                    : 'По $price за прохождение',
                                                style: tx(
                                                  18,
                                                  color: ink,
                                                  weight: FontWeight.bold,
                                                ),
                                              ),
                                            ),
                                          ),
                                        ],
                                      ),
                                      const Spacer(),
                                      if (pending.isNotEmpty)
                                        InkWell(
                                          onTap: settings,
                                          child: Text(
                                            'Проверить незавершённый бой →',
                                            style: tx(
                                              14,
                                              color: const Color(0xff94372a),
                                            ),
                                          ),
                                        )
                                      else
                                        Text(
                                          device.isEmpty
                                              ? usbHint
                                              : '${live ? "Баланс обновится перед боем" : "HSR откроется заново"}. Тратим только доступную энергию.',
                                          style: tx(
                                            short ? 12 : 13,
                                            color: dim,
                                          ),
                                          maxLines: 2,
                                          overflow: TextOverflow.ellipsis,
                                        ),
                                      gap(space),
                                      Row(
                                        children: [
                                          Expanded(
                                            child: action(
                                              'Проверить без трат',
                                              available && d != null
                                                  ? () => launch(cfg: quick)
                                                  : null,
                                              light: true,
                                              height: 36,
                                            ),
                                          ),
                                          gap(8),
                                          Expanded(
                                            child: action(
                                              'Сохранить',
                                              loaded && d != null && !busy
                                                  ? () => send('save', {
                                                      'config': quick,
                                                    })
                                                  : null,
                                              light: true,
                                              height: 36,
                                            ),
                                          ),
                                        ],
                                      ),
                                      gap(8),
                                      action(
                                        'Начать фарм',
                                        canPay && d != null
                                            ? () => launch(
                                                collect: true,
                                                cfg: quick,
                                              )
                                            : null,
                                        primary: true,
                                        icon: Icons.play_arrow_rounded,
                                        height: short ? 40 : 46,
                                      ),
                                    ],
                                  ),
                                );
                              },
                            ),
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
    },
  );
  Widget dungeonRow(Dungeon d, bool small) {
    final on = d.id == selected;
    final color = on ? ink : ivory;
    final muted = on ? dim : sub;
    return Semantics(
      selected: on,
      button: true,
      child: Material(
        color: on ? ivory : const Color(0xdf232e45),
        shape: RoundedRectangleBorder(
          borderRadius: const BorderRadius.only(
            topRight: Radius.circular(16),
            bottomLeft: Radius.circular(5),
          ),
          side: BorderSide(color: on ? gold : line, width: on ? 1.5 : 1),
        ),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: () => edit(() => select(d)),
          child: Padding(
            padding: EdgeInsets.fromLTRB(13, 11, small ? 8 : 15, 11),
            child: Row(
              children: [
                for (final l in d.loot) ...[
                  lootBox(l, size: small ? 43 : 53, relic: d.loot.length == 2),
                  gap(5),
                ],
                gap(9),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        d.name,
                        style: tx(
                          small ? 15 : 16,
                          color: color,
                          weight: FontWeight.w700,
                        ),
                      ),
                      gap(4),
                      for (final l in d.loot)
                        Text(
                          l['ru'],
                          style: tx(13, color: muted),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      if (d.loot.length == 1)
                        Text(
                          d.place,
                          style: tx(12, color: muted),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                    ],
                  ),
                ),
                gap(6),
                on
                    ? const Icon(
                        Icons.check_circle_rounded,
                        color: ink,
                        size: 23,
                      )
                    : const Icon(
                        Icons.chevron_right_rounded,
                        color: sub,
                        size: 21,
                      ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
