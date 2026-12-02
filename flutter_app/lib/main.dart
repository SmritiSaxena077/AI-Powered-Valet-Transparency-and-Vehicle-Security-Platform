import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'core/api_config.dart';
import 'core/app_theme.dart';
import 'providers/auth_provider.dart';
import 'providers/theme_provider.dart';
import 'screens/auth/login_screen.dart';
import 'screens/onboarding/welcome_onboarding_screen.dart';
import 'screens/staff/staff_home_screen.dart';
import 'screens/admin/admin_home_screen.dart';
import 'services/api_service.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await ApiConfig.load();
  final themeProvider = ThemeProvider();
  await themeProvider.load();
  // Wake up Render free-tier server immediately in background on app launch
  ApiService.warmUpBackend();
  runApp(
    MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => AuthProvider()..loadSession()),
        ChangeNotifierProvider.value(value: themeProvider),
      ],
      child: const AiValetApp(),
    ),
  );
}

class AiValetApp extends StatelessWidget {
  const AiValetApp({super.key});

  @override
  Widget build(BuildContext context) {
    final themeMode = context.watch<ThemeProvider>().themeMode;
    return MaterialApp(
      title: 'AI Valet Pro',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.lightTheme,
      darkTheme: AppTheme.navyTheme,
      themeMode: themeMode,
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
        body: Center(
          child: CircularProgressIndicator(color: AppTheme.skyBlue),
        ),
      );
    }
    if (!auth.isAuthenticated) {
      if (!auth.onboardingComplete) {
        return const WelcomeOnboardingScreen();
      }
      return const LoginScreen();
    }
    if (auth.isAdmin) {
      return const AdminHomeScreen();
    }
    return const StaffHomeScreen();
  }
}
