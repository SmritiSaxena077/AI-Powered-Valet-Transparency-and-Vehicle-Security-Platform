import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'core/api_config.dart';
import 'core/app_theme.dart';
import 'providers/auth_provider.dart';
import 'screens/auth/login_screen.dart';
import 'screens/onboarding/welcome_onboarding_screen.dart';
import 'screens/customer/customer_home_screen.dart';
import 'screens/staff/staff_home_screen.dart';
import 'screens/admin/admin_home_screen.dart';
import 'services/api_service.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await ApiConfig.load();
  // Wake up Render free-tier server immediately in background on app launch
  ApiService.warmUpBackend();
  runApp(
    ChangeNotifierProvider(
      create: (_) => AuthProvider()..loadSession(),
      child: const AiValetApp(),
    ),
  );
}

class AiValetApp extends StatelessWidget {
  const AiValetApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'AI Valet Platform',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.lightTheme,
      home: const _RootGate(),
    );
  }
}

class _RootGate extends StatelessWidget {
  const _RootGate();

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    if (!auth.initialized) {
      return const Scaffold(
        backgroundColor: AppTheme.bgCanvas,
        body: Center(
          child: CircularProgressIndicator(color: AppTheme.electricBlue),
        ),
      );
    }
    if (!auth.isAuthenticated) {
      if (!auth.onboardingComplete) {
        return const WelcomeOnboardingScreen();
      }
      return const LoginScreen();
    }
    switch (auth.user!.role) {
      case 'admin':
        return const AdminHomeScreen();
      case 'valet_staff':
        return const StaffHomeScreen();
      default:
        return const CustomerHomeScreen();
    }
  }
}
