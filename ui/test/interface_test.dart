import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';
import 'package:hsr_worker/main.dart';

void main() {
  final catalog =
      (jsonDecode(File('assets/catalog.json').readAsStringSync()) as List)
          .map((v) => Dungeon(v))
          .toList();
  itemLabels = jsonDecode(File('assets/items.json').readAsStringSync());
  test('catalog and loot', () {
    expect(catalog.length, 96);
    for (final d in catalog) {
      expect(d.loot.length, ['cave', 'ornament'].contains(d.kind) ? 2 : 1);
      expect(d.price, greaterThan(0));
      for (final x in d.loot) {
        expect(File('assets/${x["icon"]}.png').readAsBytesSync().take(4), [
          137,
          80,
          78,
          71,
        ]);
        expect(x['ru'], isNotEmpty);
      }
    }
  });
  Future<DeskState> boot(WidgetTester t, Size size) async {
    t.view.physicalSize = size;
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    await t.pumpWidget(Worker(catalog, offlineTest: true));
    final s = t.state<DeskState>(find.byType(Desk));
    s.receive({'event': 'usb', 'model': 'SM-S938B', 'android': '17'});
    s.receive({
      'event': 'data',
      'queue': {
        'targets': [
          {'id': 1217, 'count': 3, 'team': 1, 'support': '', 'enabled': true},
        ],
        'mode': 'queue',
        'day': 240,
        'session': 120,
        'keep': 0,
      },
      'quick': {'id': 1217, 'mode': 'all', 'team': 1, 'count': 1},
      'pending': [],
      'power': [0, 1797180525],
      'supports': [],
      'spent': 130,
      'counts': {'1217': 3},
      'bound': true,
    });
    await t.pumpAndSettle();
    return s;
  }

  for (final size in [
    const Size(960, 620),
    const Size(1080, 685),
    const Size(1240, 778),
  ]) {
    testWidgets('panels $size', (t) async {
      final s = await boot(t, size);
      expect(find.text('По 40 за прохождение'), findsOneWidget);
      expect(s.canPay, isTrue);
      expect(find.text('Сохранить лог'), findsOneWidget);
      expect(find.textContaining('Нужно 40'), findsNothing);
      await t.tap(find.text('По количеству'));
      await t.pumpAndSettle();
      expect(find.text('До 1 × 40 = 40'), findsOneWidget);
      for (final i in [1, 4, 2, 3, 0]) {
        if (i == 3) {
          s.receive({
            'event': 'reports',
            'items': ['2026-12-13_19-48-56_948402.txt'],
          });
          s.receive({
            'event': 'report',
            'file': '2026-12-13_19-48-56_948402.txt',
            'text':
                'Итоги\nВход  —  В игре\nТренировка · Stellar Jade × 40, Credit × 100',
          });
        }
        s.go(i);
        await t.pumpAndSettle();
      }
      await t.tap(find.text('Очередь и лимиты'));
      await t.pumpAndSettle();
      await t.tap(find.text('Добавить цель'));
      await t.pumpAndSettle();
      await t.tap(find.text('Отмена'));
      await t.pumpAndSettle();
      await t.tap(find.text('Быстрый фарм'));
      await t.pumpAndSettle();
      s.receive({
        'event': 'state',
        'live': true,
        'paused': false,
        'after': false,
        'stopping': false,
        'farm': true,
        'busy': true,
        'auto': true,
      });
      await t.pumpAndSettle();
      s.go(2);
      await t.pumpAndSettle();
      const line =
          '2-3  ·  Магазин  ·  Ур. 6  ·  Поле 6/6  ·  Запас 2/9  ·  74 мон.';
      s.receive({'event': 'match', 'text': line});
      await t.pumpAndSettle();
      expect(find.text(line), findsOneWidget);
      expect(find.text('Пауза'), findsOneWidget);
      expect(find.text('Остановить после серии'), findsOneWidget);
    });
  }
  testWidgets('Recognized party and bench on a compact screen', (t) async {
    final s = await boot(t, const Size(960, 620));
    s.go(2);
    s.receive({
      'event': 'roster',
      'team': {
        'stage': '2-5',
        'focus': 'Firefly',
        'position': 'в запасе',
        'front': ['TheHerta', 'Fugue', 'Boothill', 'Robin'],
        'back': ['Rappa', 'BlackSwan', 'Sparxie', 'AventurineWaveflair'],
        'bench': [
          'Luocha',
          '—',
          '—',
          'March7thImaginary',
          'Boothill',
          'Sunday',
          'Evernight',
          'Firefly',
        ],
      },
    });
    s.receive({
      'event': 'match',
      'text':
          '2-5  ·  Подготовка  ·  Цель Firefly (в запасе)  ·  Ур. 8  ·  Поле 8/8  ·  Запас 8/9  ·  47 мон.',
    });
    await t.pumpAndSettle();
    await t.tap(find.text('Состав'));
    await t.pumpAndSettle();
    expect(find.text('Приоритет  ·  Firefly (в запасе)'), findsOneWidget);
    expect(find.text('Fugue'), findsOneWidget);
    expect(find.text('Запас'), findsOneWidget);
    await t.tap(find.text('Закрыть'));
    await t.pumpAndSettle();
    s.receive({'event': 'started'});
    await t.pumpAndSettle();
    expect(s.lastTeam, isNull);
  });
  testWidgets('Ornaments and weekly modes in compact window', (t) async {
    final s = await boot(t, const Size(960, 620));
    await t.tap(find.text("Планарки"));
    await t.pumpAndSettle();
    expect(s.kind, 'ornament');
    await t.enterText(find.byType(EditableText), 'dramatis');
    await t.pumpAndSettle();
    expect(find.textContaining('Dramatis Personae'), findsWidgets);
    await t.tap(find.textContaining('Dramatis Personae').first);
    await t.pumpAndSettle();
    expect(s.quick['id'], 370);
    expect(s.quick['mode'], 'all');
    expect(s.canPay, isTrue);
    await t.tap(find.text('Режимы').first);
    await t.pumpAndSettle();
    for (final mode in activities) {
      await t.tap(find.text(mode.$2).first);
      await t.pumpAndSettle();
      expect(activities[s.weeklyIndex].$1, mode.$1);
    }
    expect(find.text('Продолжить'), findsOneWidget);
    expect(s.quick['id'], 370);
  });

  testWidgets('Live log lines are not editable accessibility nodes', (t) async {
    final semantics = t.ensureSemantics();
    final s = await boot(t, const Size(960, 620));
    s.go(2);
    for (final value in ['Вход', 'Валютные войны', 'Еженедельные режимы']) {
      s.receive({'event': 'stage', 'text': value});
      await t.pump();
      expect(find.byType(EditableText), findsNothing);
    }
    expect(find.textContaining('Еженедельные режимы'), findsWidgets);
    semantics.dispose();
  });
  testWidgets('Russian and English search', (t) async {
    final s = await boot(t, const Size(1150, 720));
    await t.enterText(find.byType(EditableText), 'актер');
    await t.pumpAndSettle();
    expect(find.text('Path of Insight'), findsNothing);
    await t.enterText(find.byType(EditableText), 'diviner');
    await t.pumpAndSettle();
    expect(find.text('Выбери цель'), findsOneWidget);
    await t.tap(find.text('Path of Possession').first);
    await t.pumpAndSettle();
    expect(s.quick['id'], 1215);
    await t.tap(find.text('Следы'));
    await t.pumpAndSettle();
    expect(s.target, isNull);
  });
  testWidgets('offline and unresolved expense block paid run', (t) async {
    final s = await boot(t, const Size(960, 620));
    expect(s.canPay, isTrue);
    s.receive({'event': 'usb', 'error': 'Нет USB'});
    expect(s.available, isFalse);
    await t.pumpAndSettle();
    s.receive({'event': 'usb', 'model': 'SM-S938B', 'android': '17'});
    s.receive({
      'event': 'data',
      'pending': [
        ['x', '2026', 1217, 1, 40, 120],
      ],
      'power': null,
      'spent': 0,
      'counts': {},
      'bound': true,
    });
    expect(s.canPay, isFalse);
    await t.pumpAndSettle();
    await t.sendKeyEvent(LogicalKeyboardKey.escape);
  });
}
