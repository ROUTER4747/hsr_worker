part of 'main.dart';

const night = Color(0xff0e1426),
    panel = Color(0xff202a40),
    ink = Color(0xff252633),
    gold = Color(0xfff2d394),
    ivory = Color(0xfff4f1eb),
    sub = Color(0xffbcc5d9),
    line = Color(0x35dce2ff),
    mint = Color(0xff87dfd7),
    dim = Color(0xff555764);
TextStyle tx(
  double size, {
  Color color = ivory,
  FontWeight weight = FontWeight.w500,
  double spacing = 0,
}) => TextStyle(
  fontFamily: "Helvetica Neue",
  fontSize: size,
  color: color,
  fontWeight: weight,
  letterSpacing: spacing,
  height: 1.24,
);
Widget pic(String name, double size, {Color? tint}) => Image.asset(
  'assets/$name.png',
  width: size,
  height: size,
  fit: BoxFit.contain,
  color: tint,
  filterQuality: FilterQuality.medium,
  gaplessPlayback: true,
);
Widget gap(double x) => SizedBox(width: x, height: x);
Widget diamond({Color color = gold, double size = 8}) => Transform.rotate(
  angle: math.pi / 4,
  child: Container(width: size, height: size, color: color),
);
Widget titleBar(String label, {Widget? end}) => SizedBox(
  height: 52,
  child: Row(
    children: [
      Padding(
        padding: const EdgeInsets.only(left: 4, right: 15),
        child: diamond(size: 11),
      ),
      Text(label, style: tx(27, weight: FontWeight.w700)),
      gap(20),
      const Expanded(child: Divider(color: line)),
      gap(16),
      ?end,
    ],
  ),
);
Widget action(
  String label,
  VoidCallback? onTap, {
  bool primary = false,
  IconData? icon,
  bool danger = false,
  bool light = false,
  double height = 42,
}) {
  final fg = primary
      ? ink
      : danger
      ? const Color(0xffffb1a9)
      : light
      ? ink
      : ivory;
  return SizedBox(
    height: height,
    child: OutlinedButton(
      onPressed: onTap,
      style: OutlinedButton.styleFrom(
        padding: const EdgeInsets.symmetric(horizontal: 16),
        foregroundColor: fg,
        backgroundColor: primary
            ? gold
            : light
            ? Colors.transparent
            : const Color(0x402a344b),
        disabledForegroundColor: primary
            ? const Color(0xff77716a)
            : sub.withAlpha(130),
        disabledBackgroundColor: primary
            ? const Color(0xffc7c1b6)
            : Colors.transparent,
        side: BorderSide(
          color: primary
              ? Colors.transparent
              : light
              ? const Color(0x5561616a)
              : line,
        ),
        shape: const StadiumBorder(),
        textStyle: tx(14, weight: FontWeight.w700),
      ),
      child: FittedBox(
        fit: BoxFit.scaleDown,
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (icon != null) ...[Icon(icon, size: 19), gap(8)],
            Text(label),
          ],
        ),
      ),
    ),
  );
}

const corners = BorderRadius.only(
  topRight: Radius.circular(26),
  bottomLeft: Radius.circular(10),
  topLeft: Radius.circular(5),
  bottomRight: Radius.circular(5),
);
Widget block(
  Widget body, {
  EdgeInsets padding = const EdgeInsets.all(18),
  bool light = false,
}) => Container(
  clipBehavior: Clip.antiAlias,
  decoration: BoxDecoration(
    borderRadius: corners,
    border: Border.all(color: light ? ivory : line),
    gradient: LinearGradient(
      begin: Alignment.topLeft,
      end: Alignment.bottomRight,
      colors: light
          ? [ivory, const Color(0xffe6e3df)]
          : [const Color(0xf227334d), const Color(0xf1161d30)],
    ),
  ),
  padding: padding,
  child: body,
);
Widget segments(
  List<String> labels,
  int index,
  ValueChanged<int> pick, {
  List<String>? images,
  bool light = false,
}) => Container(
  height: images == null ? 40 : 48,
  decoration: BoxDecoration(
    color: light ? const Color(0xffd7d4d2) : const Color(0x990c1221),
    borderRadius: BorderRadius.circular(7),
  ),
  padding: const EdgeInsets.all(3),
  child: Row(
    children: [
      for (int i = 0; i < labels.length; i++)
        Expanded(
          child: Semantics(
            selected: i == index,
            button: true,
            child: Material(
              color: i == index ? (light ? ink : ivory) : Colors.transparent,
              borderRadius: BorderRadius.circular(5),
              clipBehavior: Clip.antiAlias,
              child: InkWell(
                onTap: () => pick(i),
                child: Center(
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 5),
                    child: FittedBox(
                      fit: BoxFit.scaleDown,
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          if (images != null) ...[pic(images[i], 29), gap(5)],
                          Text(
                            labels[i],
                            style: tx(
                              14,
                              color: (index == i) != light
                                  ? ink
                                  : (light ? ivory : sub),
                              weight: FontWeight.w700,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
    ],
  ),
);
Widget stepper(
  int n,
  int max,
  ValueChanged<int> changed, {
  bool light = false,
  bool pad = false,
}) {
  Widget button(IconData ic, int next) => IconButton(
    onPressed: next < 1 || next > max ? null : () => changed(next),
    style: IconButton.styleFrom(
      minimumSize: const Size(32, 32),
      padding: EdgeInsets.zero,
      tapTargetSize: MaterialTapTargetSize.shrinkWrap,
      disabledForegroundColor: Colors.grey,
      foregroundColor: light ? ink : ivory,
    ),
    icon: Icon(ic, size: 18),
  );
  return Container(
    decoration: BoxDecoration(
      color: light ? Colors.white54 : night.withAlpha(150),
      borderRadius: BorderRadius.circular(24),
      border: Border.all(color: light ? Colors.black12 : line),
    ),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        button(Icons.remove, n - 1),
        SizedBox(
          width: 37,
          child: Text(
            pad ? two(n) : '$n',
            textAlign: TextAlign.center,
            style: tx(16, color: light ? ink : ivory, weight: FontWeight.bold),
          ),
        ),
        button(Icons.add, n + 1),
      ],
    ),
  );
}

Widget lootBox(Json loot, {double size = 50, bool relic = true}) => Tooltip(
  message: "${loot['ru']}\n${loot['en']}",
  child: Container(
    width: size,
    height: size,
    decoration: BoxDecoration(
      borderRadius: const BorderRadius.only(
        topRight: Radius.circular(10),
        bottomLeft: Radius.circular(4),
      ),
      gradient: LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: relic
            ? [const Color(0xff594139), const Color(0xffd99a58)]
            : [const Color(0xff40375d), const Color(0xff977bc9)],
      ),
      border: Border(
        bottom: BorderSide(
          width: 3,
          color: relic ? gold : const Color(0xffd7b4ff),
        ),
      ),
    ),
    padding: const EdgeInsets.all(2),
    child: pic(loot['icon'], size - 5),
  ),
);

class Sky extends CustomPainter {
  const Sky();
  @override
  void paint(Canvas canvas, Size s) {
    final rect = Offset.zero & s;
    canvas.drawRect(
      rect,
      Paint()
        ..shader = const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xff253652), Color(0xff101728), Color(0xff1a1933)],
        ).createShader(rect),
    );
    final rnd = math.Random(24);
    for (int i = 0; i < 430; i++) {
      final p = Offset(rnd.nextDouble() * s.width, rnd.nextDouble() * s.height);
      final paint = Paint()
        ..color = Colors.white.withAlpha(30 + rnd.nextInt(130));
      canvas.drawCircle(p, rnd.nextDouble() * 1.1, paint);
      if (i % 27 == 1) {
        canvas.drawLine(p - const Offset(0, 4), p + const Offset(0, 4), paint);
        canvas.drawLine(p - const Offset(3, 0), p + const Offset(3, 0), paint);
      }
    }
    canvas.save();
    canvas.translate(s.width * .8, s.height * .45);
    canvas.rotate(-.43);
    for (final d in [0.0, 12.0, 90.0]) {
      canvas.drawOval(
        Rect.fromCenter(
          center: Offset.zero,
          width: s.width * 1.6 + d,
          height: s.height * .85 + d,
        ),
        Paint()
          ..color = gold.withAlpha(39)
          ..style = PaintingStyle.stroke
          ..strokeWidth = .7,
      );
    }
    canvas.restore();
  }

  @override
  bool shouldRepaint(CustomPainter old) => false;
}

class Emblem extends CustomPainter {
  const Emblem();
  @override
  void paint(Canvas c, Size s) {
    c.translate(s.width / 2, s.height / 2);
    c.scale(s.width / 40);
    final pen = Paint()
      ..color = gold
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.5;
    c.drawCircle(Offset.zero, 15, pen);
    c.rotate(-.62);
    c.drawOval(
      Rect.fromCenter(center: Offset.zero, width: 45, height: 13),
      pen,
    );
    c.rotate(.62);
    c.drawPath(
      Path()
        ..moveTo(0, -20)
        ..lineTo(3, -4)
        ..lineTo(13, 0)
        ..lineTo(3, 3)
        ..lineTo(0, 20)
        ..lineTo(-3, 4)
        ..lineTo(-13, 0)
        ..lineTo(-3, -4)
        ..close(),
      Paint()..color = ivory,
    );
    c.drawCircle(const Offset(13, -11), 3, Paint()..color = gold);
  }

  @override
  bool shouldRepaint(CustomPainter old) => false;
}

Widget art(String asset, {bool left = false}) => LayoutBuilder(
  builder: (ctx, c) {
    final w = c.maxWidth;
    final h = c.maxHeight;
    final sz = math.max(w * 1.09, h * 1.4);
    return Stack(
      fit: StackFit.expand,
      children: [
        DecoratedBox(
          decoration: BoxDecoration(
            gradient: RadialGradient(
              center: const Alignment(.5, -.35),
              radius: 1.13,
              colors: [
                asset == 'hero1001'
                    ? const Color(0xff616ea2)
                    : const Color(0xff455b94),
                const Color(0xff222c48),
                night,
              ],
            ),
          ),
        ),
        const CustomPaint(painter: Sky()),
        Positioned(
          top: h * .43 - sz * .337,
          left: w * (left ? .52 : .66) - sz * .50,
          width: sz,
          height: sz,
          child: pic(asset, sz),
        ),
        if (!left)
          const DecoratedBox(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                colors: [
                  Color(0xff15192c),
                  Color(0xcc15192c),
                  Colors.transparent,
                ],
                stops: [0, .27, .68],
              ),
            ),
          ),
        const DecoratedBox(
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.bottomCenter,
              end: Alignment.topCenter,
              colors: [Color(0xc0101425), Colors.transparent],
              stops: [0, .27],
            ),
          ),
        ),
      ],
    );
  },
);
