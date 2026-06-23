import 'package:flutter/material.dart';

/// iOS Style Calendar Year View
/// Reconstructed from iOS Calendar app crawl data via:
/// app-ui-crawler → layout-engine → flutter-sandbox → visual-diff
class CalendarYearView extends StatelessWidget {
  const CalendarYearView({super.key});

  @override
  Widget build(BuildContext context) {
    return Container(
      color: Colors.white,
      child: Column(
        children: [
          _buildNavBar(),
          Expanded(child: _buildCalendarGrid()),
          _buildToolbar(),
        ],
      ),
    );
  }

  // Nav bar: search + add buttons (from crawl: y=47, h=54)
  Widget _buildNavBar() {
    return Container(
      height: 44,
      padding: const EdgeInsets.symmetric(horizontal: 8),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          _navBtn(Icons.search),
          _navBtn(Icons.add),
        ],
      ),
    );
  }

  Widget _navBtn(IconData icon) {
    return Container(
      width: 36, height: 36,
      decoration: BoxDecoration(
        color: Colors.grey.shade200, shape: BoxShape.circle),
      child: Icon(icon, color: Colors.black87, size: 18),
    );
  }

  // Calendar grid: 2025/2026/2027 year sections, 3 cols × 4 rows months
  Widget _buildCalendarGrid() {
    final years = ['2025年', '2026年', '2027年'];
    final months = ['1月','2月','3月','4月','5月','6月',
                    '7月','8月','9月','10月','11月','12月'];
    final currentMonth = 6; // June 2026

    final rows = <Widget>[];
    for (int yi = 0; yi < 3; yi++) {
      rows.add(Padding(
        padding: const EdgeInsets.only(top: 16, bottom: 8, left: 8),
        child: Text(years[yi], style: const TextStyle(
            fontSize: 28, fontWeight: FontWeight.bold, color: Colors.black)),
      ));

      for (int r = 0; r < 4; r++) {
        final rowMonths = <Widget>[];
        for (int c = 0; c < 3; c++) {
          final mi = yi * 12 + r * 3 + c;
          final isCurrent = (yi == 1 && months[mi % 12] == '${currentMonth}月');
          rowMonths.add(Expanded(child: Padding(
            padding: const EdgeInsets.all(2),
            child: _monthBtn(months[mi % 12], isCurrent),
          )));
        }
        rows.add(Padding(
          padding: const EdgeInsets.only(bottom: 4),
          child: Row(children: rowMonths),
        ));
      }
    }
    return ListView(padding: const EdgeInsets.all(12), children: rows);
  }

  Widget _monthBtn(String month, bool isCurrent) {
    return Container(
      height: 140,
      decoration: BoxDecoration(
        color: isCurrent ? Colors.red.shade400 : Colors.grey.shade100,
        borderRadius: BorderRadius.circular(10),
      ),
      child: Center(child: Text(month, style: TextStyle(
          fontSize: 17,
          fontWeight: isCurrent ? FontWeight.bold : FontWeight.normal,
          color: isCurrent ? Colors.white : Colors.black87)),
      ),
    );
  }

  // Bottom toolbar: Today / Calendar / Inbox (from crawl: y=758, h=86)
  Widget _buildToolbar() {
    return Container(
      height: 80,
      decoration: BoxDecoration(
        color: Colors.grey.shade50,
        border: Border(top: BorderSide(color: Colors.grey.shade300)),
      ),
      child: SafeArea(
        top: false,
        child: Row(
          mainAxisAlignment: MainAxisAlignment.spaceEvenly,
          children: [
            _tab(Icons.today, '今天'),
            _tab(Icons.calendar_month, '日历'),
            _tab(Icons.inbox, '收件箱'),
          ],
        ),
      ),
    );
  }

  Widget _tab(IconData icon, String label) {
    return Column(mainAxisSize: MainAxisSize.min, children: [
      Icon(icon, color: Colors.black54, size: 26),
      const SizedBox(height: 2),
      Text(label, style: const TextStyle(color: Colors.black54, fontSize: 11)),
    ]);
  }
}
