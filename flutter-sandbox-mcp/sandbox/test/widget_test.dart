import 'package:flutter_test/flutter_test.dart';
import 'package:calendar_app/main.dart';

void main() {
  testWidgets('CalendarYearView renders without overflow', (tester) async {
    await tester.pumpWidget(const CalendarApp());
    await tester.pumpAndSettle();
    expect(find.byType(CalendarApp), findsOneWidget);
  });
}
