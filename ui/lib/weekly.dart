part of 'main.dart';

const activities = [
  (
    'currency',
    'Currency Wars',
    'Overclock Gambit  ·  A0',
    'Collect orbs and build a team. If the bench overflows, one low-cost reserve card may be sold per stage.',
    'sword',
  ),
  (
    'divergent',
    'Divergent Universe',
    'Cyclical Extrapolation  ·  V',
    'Select four characters. The assistant opens the challenge. Explore zones and manage saves manually.',
    'guide',
  ),
  (
    'simulated',
    'Simulated Universe',
    'World 9  ·  IV',
    'Select four characters. The assistant picks The Hunt, blessings and resonance. Move between zones manually.',
    'team',
  ),
];

extension WeeklyPanel on DeskState {
  Future<void> showRoster(Json team) => showDialog<void>(
    context: context,
    builder: (ctx) => AlertDialog(
      backgroundColor: panel,
      title: Text(
        'Lineup  ·  ${team["stage"]}',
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
                    ? 'Auto selection by price and position'
                    : 'Priority  ·  ${team["focus"]} (${team["position"]})',
                style: tx(16, color: gold),
              ),
              for (final row in [
                ('front', 'Front row'),
                ('back', 'Back row'),
                ('bench', 'Bench'),
              ]) ...[
                gap(16),
                Text(row.$2, style: tx(14, color: sub)),
                gap(6),
                if ((team[row.$1] as List).isEmpty)
                  Text('Empty', style: tx(14)),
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
                'Last preparation screen. A dash marks an item or unknown card. The game keeps running.',
                style: tx(13, color: sub),
              ),
            ],
          ),
        ),
      ),
      actions: [action('Close', () => Navigator.pop(ctx), primary: true)],
    ),
  );

  Future<void> startActivity(String kind) async {
    if (!available || kind == 'resume' && !live) return;
    if (!live &&
        !await confirm(
          'Open HSR?',
          'The game will restart on a virtual display. Using the current account on Europe.',
          'Continue',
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
          'Modes',
          end: Text('Beta  ·  No power cost', style: tx(14, color: gold)),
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
                      'Uses the current account. Your farm plan and linked profile stay unchanged.',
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
                        'If the assistant stops',
                        style: tx(15, weight: FontWeight.bold),
                      ),
                      gap(5),
                      Text(
                        'Complete the step manually on Game screen, then return here and select Continue.',
                        style: tx(14, color: sub),
                      ),
                      const Spacer(),
                      Row(
                        children: [
                          Expanded(
                            child: action(
                              'Open',
                              available ? () => startActivity('open') : null,
                            ),
                          ),
                          gap(8),
                          Expanded(
                            child: action(
                              'Continue',
                              live && available
                                  ? () => startActivity('resume')
                                  : null,
                            ),
                          ),
                          gap(8),
                          Expanded(
                            child: action(
                              'Start',
                              available ? () => startActivity('play') : null,
                              primary: true,
                            ),
                          ),
                        ],
                      ),
                      gap(9),
                      Text(
                        weeklyIndex == 0
                            ? 'Start resumes a saved match or starts a new one.'
                            : 'Open goes to the lobby. Start launches a run.',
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
