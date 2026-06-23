import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import '../lib/generated_ui.dart';

void main() {
  testWidgets('UI Render Test', (WidgetTester tester) async {
    // iPhone 13 标准分辨率
    tester.view.physicalSize = const Size(1170, 2532);
    tester.view.devicePixelRatio = 3.0;

    // 收集所有渲染异常
    final List<FlutterErrorDetails> renderErrors = [];
    FlutterError.onError = (FlutterErrorDetails details) {
      renderErrors.add(details);
    };

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: CalendarWidget(),
        ),
      ),
    );

    // 多帧 pump 确保布局完成
    await tester.pump();
    await tester.pump();
    await tester.pump();

    // 断言：不应该有任何渲染异常
    if (renderErrors.isNotEmpty) {
      final msg = renderErrors.map((e) => e.exceptionAsString()).join(' | ');
      // 包含 RenderFlex 等关键词方便解析
      throw Exception('RENDER_ERROR: $msg');
    }
  });
}
