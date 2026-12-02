import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:ai_valet_app/main.dart';
import 'package:ai_valet_app/providers/auth_provider.dart';
import 'package:ai_valet_app/screens/auth/login_screen.dart';
import 'package:ai_valet_app/screens/staff/vehicle_registration_screen.dart';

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

  testWidgets('LoginScreen only exposes Valet Staff and Management (no Customer login)', (WidgetTester tester) async {
    await tester.pumpWidget(
      ChangeNotifierProvider(
        create: (_) => AuthProvider(),
        child: const MaterialApp(home: LoginScreen()),
      ),
    );

    expect(find.text('Operations Sign In'), findsOneWidget);
    expect(find.text('Valet Staff'), findsOneWidget);
    expect(find.text('Management'), findsOneWidget);
    expect(find.text('Customer'), findsNothing);
    expect(find.text('Register'), findsNothing);
  });

  testWidgets('VehicleRegistrationScreen renders required fields and camera slots', (WidgetTester tester) async {
    await tester.pumpWidget(
      const MaterialApp(home: VehicleRegistrationScreen()),
    );

    expect(find.text('Register New Vehicle'), findsOneWidget);
    await tester.scrollUntilVisible(
      find.text('Front View'),
      250.0,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.text('Front View'), findsOneWidget);
    expect(find.text('Rear View'), findsOneWidget);
  });
}
