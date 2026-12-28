part of 'main.dart';

const activities = [
  (
    'currency',
    'Валютные войны',
    'Overclock Gambit  ·  A0',
    'Помощник собирает сферы и подбирает героев по составу. При переполнении может продать одну дешёвую карту из запаса за этап.',
    'sword',
  ),
  (
    'divergent',
    'Расходящаяся вселенная',
    'Циклическая экстраполяция  ·  V',
    'Нужны четыре выбранных персонажа. Помощник открывает испытание. Исследование зон и решения по сохранениям остаются за тобой.',
    'guide',
  ),
  (
    'simulated',
    'Виртуальная вселенная',
    'Мир 9  ·  IV',
    'Выбери отряд из четырёх героев. Помощник выберет Охоту, благословения и резонанс. В части боевых зон он подойдёт к врагу. Переходы между зонами вручную.',
    'team',
  ),
];

extension WeeklyPanel on DeskState {
  Future<void> showRoster(Json team) => showDialog<void>(
    context: context,
    builder: (ctx) => AlertDialog(
      backgroundColor: panel,
      title: Text(
        'Состав  ·  ${team["stage"]}',
        style: tx(22, weight: FontWeight.bold),
      ),
      content: SizedBox(
        width: 470,
        child: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                team['focus'] == ''
                    ? 'Автоподбор по цене и позиции'
                    : 'Приоритет  ·  ${team["focus"]} (${team["position"]})',
                style: tx(16, color: gold),
              ),
              for (final row in [
                ('front', 'Передний ряд'),
                ('back', 'Задний ряд'),
                ('bench', 'Запас'),
              ]) ...[
                gap(16),
                Text(row.$2, style: tx(14, color: sub)),
                gap(6),
                if ((team[row.$1] as List).isEmpty)
                  Text('Пусто', style: tx(14)),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    for (final name in team[row.$1])
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 5,
                        ),
                        decoration: BoxDecoration(
                          color: name == team['focus'] ? gold : night,
                          borderRadius: BorderRadius.circular(5),
                        ),
                        child: Text(
                          name,
                          style: tx(
                            14,
                            color: name == team['focus'] ? ink : ivory,
                          ),
                        ),
                      ),
                  ],
                ),
              ],
              gap(18),
              Text(
                'Снимок с последнего экрана подготовки. Прочерк означает предмет или нераспознанную карту. Игра продолжается.',
                style: tx(13, color: sub),
              ),
            ],
          ),
        ),
      ),
      actions: [action('Закрыть', () => Navigator.pop(ctx), primary: true)],
    ),
  );

  Future<void> startActivity(String kind) async {
    if (!available || kind == 'resume' && !live) return;
    if (!live &&
        !await confirm(
          'Открыть HSR?',
          'Игра перезапустится на виртуальном экране Mac. Будет использован текущий аккаунт Europe.',
          'Продолжить',
        ))
      return;
    if (!mounted || !available) return;
    edit(() {
      starting = true;
      openingMode = true;
    });
    send('weekly', {'mode': activities[weeklyIndex].$1, 'action': kind});
  }

  Widget weeklyPage() {
    final current = activities[weeklyIndex];
    return Column(
      children: [
        titleBar(
          'Режимы',
          end: Text('Бета  ·  Без энергии', style: tx(14, color: gold)),
        ),
        gap(16),
        Expanded(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Expanded(
                flex: 4,
                child: Column(
                  children: [
                    for (final (i, mode) in activities.indexed) ...[
                      InkWell(
                        onTap: () => edit(() => weeklyIndex = i),
                        child: block(
                          Row(
                            children: [
                              pic(
                                mode.$5,
                                32,
                                tint: weeklyIndex == i ? ink : gold,
                              ),
                              gap(12),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      mode.$2,
                                      style: tx(
                                        16,
                                        color: weeklyIndex == i ? ink : ivory,
                                        weight: FontWeight.bold,
                                      ),
                                    ),
                                    gap(5),
                                    Text(
                                      mode.$3,
                                      style: tx(
                                        13,
                                        color: weeklyIndex == i ? ink : sub,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              if (i == weeklyIndex) diamond(color: ink),
                            ],
                          ),
                          light: i == weeklyIndex,
                        ),
                      ),
                      gap(12),
                    ],
                    const Spacer(),
                    Text(
                      'Работает на текущем аккаунте. План фарма и привязка профиля сохранятся.',
                      style: tx(14, color: sub),
                    ),
                    gap(10),
                  ],
                ),
              ),
              gap(18),
              Expanded(
                flex: 6,
                child: block(
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          pic(current.$5, 36, tint: gold),
                          gap(12),
                          Expanded(
                            child: Text(
                              current.$2,
                              style: tx(22, weight: FontWeight.bold),
                            ),
                          ),
                        ],
                      ),
                      gap(12),
                      Text(current.$3, style: tx(16, color: gold)),
                      gap(10),
                      Text(current.$4, style: tx(16)),
                      gap(16),
                      const Divider(color: line),
                      gap(8),
                      Text(
                        'Если помощник остановился',
                        style: tx(15, weight: FontWeight.bold),
                      ),
                      gap(5),
                      Text(
                        'На вкладке «Экран игры» выполни нужный шаг вручную. Вернись сюда и нажми «Продолжить».',
                        style: tx(14, color: sub),
                      ),
                      const Spacer(),
                      Row(
                        children: [
                          Expanded(
                            child: action(
                              'Открыть',
                              available ? () => startActivity('open') : null,
                            ),
                          ),
                          gap(8),
                          Expanded(
                            child: action(
                              'Продолжить',
                              live && available
                                  ? () => startActivity('resume')
                                  : null,
                            ),
                          ),
                          gap(8),
                          Expanded(
                            child: action(
                              'Начать',
                              available ? () => startActivity('play') : null,
                              primary: true,
                            ),
                          ),
                        ],
                      ),
                      gap(9),
                      Text(
                        weeklyIndex == 0
                            ? '«Начать» продолжит сохранённый матч или начнёт один новый.'
                            : '«Открыть» ведёт в меню. «Начать» запускает сценарий.',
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
  }
}
