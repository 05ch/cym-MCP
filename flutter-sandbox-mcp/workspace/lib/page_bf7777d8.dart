import 'package:flutter/material.dart';

/// Auto-generated from IR tree by ir_to_flutter
/// Semantic roles: action:19, display:4, indicator:1, nav:3
class Pagebf7777d8Widget extends StatelessWidget {
  const Pagebf7777d8Widget({super.key});

  static const Color _darkGray = Color(0xFF333333);

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 390,
      height: 844,
      color: Colors.black,
      child: Column(
        children: [
    // ===== NavigationBar (y:62, h:54) =====
    const SizedBox(height: 62),
    SizedBox(
      height: 54,
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          const SizedBox(width: 36),
          Padding(padding: const EdgeInsets.only(right: 12), child: _navBtn(Icons.add)),
        ],
      ),
    ),

    // ===== Display area (127 wide) =====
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

    // ===== Display area (125 wide) =====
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

    // ===== TabBar (h:86) =====
    const Spacer(),
    Container(
      height: 86,
      decoration: const BoxDecoration(
        color: Color(0xFF1C1C1E),
        border: Border(top: BorderSide(color: Color(0xFF38383A), width: 0.5)),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceEvenly,
        children: [
          _tab("Today", Icons.circle),
        ],
      ),
    ),

    // ===== NavigationBar (y:78, h:54) =====
    const SizedBox(height: 78),
    SizedBox(
      height: 54,
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Padding(padding: const EdgeInsets.only(left: 12), child: _navBtn(Icons.arrow_back_ios)),
          const SizedBox(width: 36),
        ],
      ),
    ),

    // ===== Calendar Grid (19 items, 7 rows × 3 cols) =====
    Expanded(
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16),
        child: GridView.count(
          crossAxisCount: 3,
          childAspectRatio: 1.0,
          mainAxisSpacing: 2,
          crossAxisSpacing: 2,
          children: [
        _dayBtn('1'),
        _dayBtn('2'),
        _dayBtn('3'),
        _dayBtn('4'),
        _dayBtn('5'),
        _dayBtn('6'),
        _dayBtn('7'),
        _dayBtn('8'),
        _dayBtn('9'),
        _dayBtn('10'),
        _dayBtn('11'),
        _dayBtn('12'),
        _dayBtn('13'),
        _dayBtn('14'),
        _dayBtn('15'),
        _dayBtn('16'),
        _dayBtn('17'),
        _dayBtn('18'),
        _dayBtn('19'),
          ],
        ),
      ),
    ),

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

  Widget _dayBtn(String day) {
    return Container(
      decoration: BoxDecoration(
        color: const Color(0xFF2C2C2E),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Center(
        child: Text(
          day,
          style: const TextStyle(color: Colors.white, fontSize: 16),
        ),
      ),
    );
  }
}
