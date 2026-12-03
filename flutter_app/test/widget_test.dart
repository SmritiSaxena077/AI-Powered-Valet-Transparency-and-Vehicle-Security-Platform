import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:ai_valet_app/main.dart';
import 'package:ai_valet_app/providers/auth_provider.dart';
import 'package:ai_valet_app/providers/theme_provider.dart';
import 'package:ai_valet_app/screens/auth/login_screen.dart';
import 'package:ai_valet_app/screens/staff/vehicle_registration_screen.dart';
import 'package:ai_valet_app/widgets/dashboard_charts.dart';
import 'package:ai_valet_app/widgets/vehicle_3d_viewer.dart';

void main() {
  testWidgets('AiValetApp builds cleanly with ThemeProvider & AuthProvider', (WidgetTester tester) async {
    await tester.pumpWidget(
      MultiProvider(
        providers: [
          ChangeNotifierProvider(create: (_) => AuthProvider()),
          ChangeNotifierProvider(create: (_) => ThemeProvider()),
        ],
        child: const AiValetApp(),
      ),
    );
    expect(find.byType(MaterialApp), findsOneWidget);
  });

  testWidgets('LoginScreen shows Quick Role Access without Customer login or hardcoded passwords', (WidgetTester tester) async {
    await tester.pumpWidget(
      MultiProvider(
        providers: [
          ChangeNotifierProvider(create: (_) => AuthProvider()),
          ChangeNotifierProvider(create: (_) => ThemeProvider()),
        ],
        child: const MaterialApp(home: LoginScreen()),
      ),
    );

    expect(find.text('Quick Role Access'), findsOneWidget);
    expect(find.text('Valet Staff'), findsOneWidget);
    expect(find.text('Management'), findsOneWidget);
    expect(find.text('Sign In'), findsOneWidget);
    expect(find.text('Register'), findsOneWidget);
    expect(find.text('Customer'), findsNothing);
    expect(find.text('admin@valetai.com'), findsNothing);
    expect(find.text('staff@valetai.com'), findsNothing);

    // Tapping Register under Valet Staff reveals registration fields
    await tester.tap(find.text('Register'));
    await tester.pumpAndSettle();
    expect(find.text('Valet Staff Registration'), findsOneWidget);
    expect(find.textContaining('Employee ID'), findsOneWidget);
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

  testWidgets('Vehicle3DViewer renders interactive 3D preview and view angle buttons', (WidgetTester tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: Vehicle3DViewer(
              brand: 'Hyundai',
              model: 'Creta',
              colorName: 'Obsidian Black',
              vehicleType: 'SUV',
              licensePlate: 'DL01AB4321',
            ),
          ),
        ),
      ),
    );

    expect(find.textContaining('Interactive 3D Body Preview'), findsOneWidget);
    expect(find.text('Front'), findsOneWidget);
    expect(find.text('Rear'), findsOneWidget);
    expect(find.text('Left'), findsOneWidget);
    expect(find.text('Right'), findsOneWidget);
  });

  testWidgets('SpotActivityAreaChart renders 7-day real series', (WidgetTester tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: SpotActivityAreaChart(
            series: [
              {'day': 'Mon', 'checkins': 1},
              {'day': 'Tue', 'checkins': 3},
            ],
          ),
        ),
      ),
    );
    expect(find.text('Check-In Activity (7 Days)'), findsOneWidget);
    expect(find.text('Mon'), findsOneWidget);
    expect(find.text('Tue'), findsOneWidget);
  });
}
