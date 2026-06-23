import 'package:flutter/material.dart';

/// Auto-generated from IR tree by ir_to_flutter
/// Semantic roles: display:1, keyboard:1, nav:1
class FinalTest extends StatelessWidget {
  const FinalTest({super.key});

  static const Color _darkGray = Color(0xFF333333);
  static const Color _orange = Color(0xFFFF9F0A);
  static const Color _lightGray = Color(0xFFA5A5A5);
  static const double _btnSize = 84.0;
  static const double _radius = 42.0;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 390,
      height: 844,
      color: Colors.black,
      child: Column(
        children: [
    // ===== NavigationBar (y:0, h:0) =====
    const SizedBox(height: 0),
    SizedBox(
      height: 0,
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Padding(padding: const EdgeInsets.only(left: 12), child: _navBtn(Icons.arrow_back_ios)),
          const SizedBox(width: 36),
        ],
      ),
    ),

    // ===== Display area (0 wide) =====
    Padding(
      padding: const EdgeInsets.fromLTRB(24, 0, 24, 4),
      child: Text(
        '',
        style: TextStyle(
          color: Colors.white70,
          fontSize: 32,
          fontWeight: FontWeight.w600,
        ),
      ),
    ),

    // ===== Keyboard (20 keys, 1 rows) =====
    _row5(),

        ],
      ),
    );
  }


  Widget _navBtn(IconData icon) {
    return Container(
      width: 36,
      height: 36,
      decoration: const BoxDecoration(
        color: _darkGray,
        shape: BoxShape.circle,
      ),
      child: Center(
        child: Icon(icon, color: Colors.white, size: 18),
      ),
    );
  }

  Widget _tab(String label, IconData icon) {
    return Expanded(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, color: Colors.white, size: 22),
          const SizedBox(height: 2),
          Text(label, style: const TextStyle(color: Colors.white, fontSize: 10)),
        ],
      ),
    );
  }

  Widget _btn(String label, {Color bg = _darkGray, Color fg = Colors.white}) {
    return SizedBox(
      width: _btnSize,
      height: _btnSize,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(_radius),
        ),
        child: Center(
          child: Text(
            label,
            style: TextStyle(
              color: fg,
              fontSize: 32,
              fontWeight: FontWeight.w500,
            ),
          ),
        ),
      ),
    );
  }

  Widget _row(List<Widget> children) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: children,
      ),
    );
  }

  Widget _row5() {
    const double doubleW = _btnSize * 2 + 10;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          SizedBox(
            width: doubleW,
            height: _btnSize,
            child: DecoratedBox(
              decoration: BoxDecoration(
                color: _darkGray,
                borderRadius: BorderRadius.circular(_radius),
              ),
              child: const Center(
                child: Text(
                  '0',
                  style: TextStyle(
                    color: Colors.white,
                    fontSize: 32,
                    fontWeight: FontWeight.w500,
                  ),
                ),
              ),
            ),
          ),
          _btn('.'),
          _btn('=', bg: _orange),
        ],
      ),
    );
  }

  Widget _gap() => const SizedBox(height: 7);
}
