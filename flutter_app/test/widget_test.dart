import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:ai_valet_app/main.dart';
import 'package:ai_valet_app/providers/auth_provider.dart';
import 'package:ai_valet_app/providers/theme_provider.dart';
import 'package:ai_valet_app/screens/auth/login_screen.dart';
import 'package:ai_valet_app/screens/staff/ticket_detail_sheet.dart';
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
    await tester.scrollUntilVisible(
      find.text('Wheels & Tyres'),
      250.0,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.text('Bonnet & Windshield'), findsOneWidget);
    expect(find.text('Wheels & Tyres'), findsOneWidget);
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

  testWidgets('Vehicle3DViewer renders real damage part markers & opens evidence modal on tap', (WidgetTester tester) async {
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
              inspectionData: {
                'before_parking_photos': [
                  {'angle': 'rear', 'url': ''},
                ],
                'after_handover_photos': [
                  {'angle': 'rear', 'url': ''},
                ],
                'damage_reports': [
                  {
                    'angle': 'rear',
                    'vehicle_part': 'Rear bumper',
                    'damage_type': 'dent',
                    'confidence_score': 0.91,
                    'is_new_damage': true,
                    'classification_status': 'POSSIBLE NEW DAMAGE',
                    'summary': 'New dent detected on Rear bumper',
                  },
                ],
              },
            ),
          ),
        ),
      ),
    );

    expect(find.text('New Damage'), findsOneWidget);
    expect(find.text('Rear bumper: dent'), findsOneWidget);
    await tester.tap(find.text('Rear bumper: dent'));
    await tester.pumpAndSettle();

    expect(find.textContaining('Comparison Result: POSSIBLE NEW DAMAGE'), findsOneWidget);
    expect(find.text('Vehicle Part: Rear bumper'), findsOneWidget);
    expect(find.text('ENTRY PHOTO'), findsOneWidget);
    expect(find.text('EXIT PHOTO'), findsOneWidget);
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

  testWidgets('Verify Customer OTP dialog shows two-step verification with handover initially disabled', (WidgetTester tester) async {
    await tester.pumpWidget(
      MultiProvider(
        providers: [
          ChangeNotifierProvider(create: (_) => AuthProvider()),
          ChangeNotifierProvider(create: (_) => ThemeProvider()),
        ],
        child: MaterialApp(
          home: Builder(
            builder: (ctx) => Scaffold(
              body: ElevatedButton(
                onPressed: () => showHandoverVerificationDialog(
                  ctx,
                  ticketId: 1,
                  plate: 'DL01AB4321',
                  customerName: 'Arjun Mehta',
                  ticketUuid: 'TKT-1234ABCD',
                  slotNumber: 'A-101',
                ),
                child: const Text('Open OTP Dialog'),
              ),
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.text('Open OTP Dialog'));
    await tester.pumpAndSettle();

    expect(find.text('Verify Customer OTP'), findsOneWidget);
    expect(find.textContaining('Vehicle Number: DL01AB4321'), findsOneWidget);
    expect(find.textContaining('Customer Ticket ID: TKT-1234ABCD'), findsOneWidget);
    expect(find.text('Enter 6-Digit OTP *'), findsOneWidget);
    expect(find.text('Verify OTP'), findsOneWidget);
    expect(find.text('Confirm Final Handover'), findsOneWidget);
    final confirmBtn = tester.widget<ElevatedButton>(
      find.widgetWithText(ElevatedButton, 'Confirm Final Handover'),
    );
    expect(confirmBtn.onPressed, isNull);
  });
}
