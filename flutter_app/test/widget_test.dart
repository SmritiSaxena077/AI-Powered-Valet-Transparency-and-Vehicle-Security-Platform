import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:ai_valet_app/main.dart';
import 'package:ai_valet_app/providers/auth_provider.dart';

void main() {
  testWidgets('AiValetApp builds cleanly', (WidgetTester tester) async {
    await tester.pumpWidget(
      ChangeNotifierProvider(
        create: (_) => AuthProvider(),
        child: const AiValetApp(),
      ),
    );
    expect(find.byType(MaterialApp), findsOneWidget);
  });
}
