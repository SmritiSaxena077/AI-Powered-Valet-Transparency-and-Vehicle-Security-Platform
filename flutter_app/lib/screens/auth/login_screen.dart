import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_config.dart';
import '../../core/app_theme.dart';
import '../../providers/auth_provider.dart';
import '../../services/api_service.dart';
import '../../widgets/settings_sheet.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _emailCtrl = TextEditingController();
  final _passCtrl = TextEditingController();
  bool _obscure = true;
  String? _error;
  bool? _serverOnline; // null = checking, true = online, false = offline

  @override
  void initState() {
    super.initState();
    _wakeServer();
  }

  Future<void> _wakeServer() async {
    if (mounted) setState(() => _serverOnline = null);
    final ok = await ApiService.warmUpBackend();
    if (mounted) setState(() => _serverOnline = ok);
  }

  @override
  void dispose() {
    _emailCtrl.dispose();
    _passCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit([String? demoEmail, String? demoPass]) async {
    setState(() => _error = null);
    final email = demoEmail ?? _emailCtrl.text.trim();
    final pass = demoPass ?? _passCtrl.text;

    if (email.isEmpty || pass.isEmpty) {
      setState(() => _error = 'Please enter staff or management credentials.');
      return;
    }

    try {
      await context.read<AuthProvider>().login(email, pass);
      if (mounted) {
        Navigator.of(context).popUntil((route) => route.isFirst);
      }
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    }
  }

  Future<void> _showServerConfigDialog() async {
    final ctrl = TextEditingController(text: ApiConfig.baseUrl);
    final mapsCtrl = TextEditingController(text: ApiConfig.googleMapsApiKey);
    await showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppTheme.surfaceCard,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(20),
          side: const BorderSide(color: AppTheme.borderNavy),
        ),
        title: const Row(
          children: [
            Icon(Icons.settings_ethernet, color: AppTheme.skyBlue),
            SizedBox(width: 8),
            Text(
              'Backend & Maps Config',
              style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold, color: AppTheme.textPrimary),
            ),
          ],
        ),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Wrap(
                spacing: 8,
                runSpacing: 6,
                children: [
                  ActionChip(
                    label: const Text('Render Cloud', style: TextStyle(fontSize: 11)),
                    onPressed: () => ctrl.text = ApiConfig.renderCloudUrl,
                  ),
                  ActionChip(
                    label: const Text('Android Emulator', style: TextStyle(fontSize: 11)),
                    onPressed: () => ctrl.text = ApiConfig.emulatorUrl,
                  ),
                  ActionChip(
                    label: const Text('Localhost', style: TextStyle(fontSize: 11)),
                    onPressed: () => ctrl.text = ApiConfig.localhostUrl,
                  ),
                ],
              ),
              const SizedBox(height: 12),
              TextField(
                controller: ctrl,
                decoration: const InputDecoration(
                  labelText: 'Backend API URL',
                  hintText: ApiConfig.renderCloudUrl,
                  prefixIcon: Icon(Icons.link, size: 20),
                ),
              ),
              const SizedBox(height: 14),
              TextField(
                controller: mapsCtrl,
                decoration: const InputDecoration(
                  labelText: 'Google Maps API Key',
                  hintText: 'AIzaSy...',
                  prefixIcon: Icon(Icons.map_outlined, size: 20),
                ),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () async {
              await ApiConfig.setCustomUrl('');
              await ApiConfig.setGoogleMapsKey('');
              if (ctx.mounted) Navigator.pop(ctx);
              _wakeServer();
            },
            child: const Text('Reset Default', style: TextStyle(color: AppTheme.textMuted)),
          ),
          ElevatedButton(
            onPressed: () async {
              await ApiConfig.setCustomUrl(ctrl.text);
              await ApiConfig.setGoogleMapsKey(mapsCtrl.text);
              if (ctx.mounted) Navigator.pop(ctx);
              _wakeServer();
            },
            child: const Text('Save Settings'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final loading = context.watch<AuthProvider>().isLoading;

    return Scaffold(
      body: Container(
        decoration: AppTheme.isDark(context)
            ? const BoxDecoration(gradient: AppTheme.pageBackgroundGradient)
            : BoxDecoration(color: Theme.of(context).scaffoldBackgroundColor),
        child: SafeArea(
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 16),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 420),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    // Brand Header
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Expanded(
                          child: Row(
                            children: [
                              Container(
                                width: 48,
                                height: 48,
                                decoration: BoxDecoration(
                                  gradient: const LinearGradient(
                                    colors: [AppTheme.electricBlue, Color(0xFF1D4ED8)],
                                  ),
                                  borderRadius: BorderRadius.circular(14),
                                  boxShadow: AppTheme.cardShadow,
                                ),
                                child: const Icon(
                                  Icons.directions_car_filled_rounded,
                                  color: Colors.white,
                                  size: 26,
                                ),
                              ),
                              const SizedBox(width: 12),
                              const Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      'AI Valet Pro',
                                      overflow: TextOverflow.ellipsis,
                                      style: TextStyle(
                                        fontSize: 22,
                                        fontWeight: FontWeight.w800,
                                        color: AppTheme.textPrimary,
                                      ),
                                    ),
                                    Text(
                                      'Valet Staff & Management Console',
                                      overflow: TextOverflow.ellipsis,
                                      style: TextStyle(
                                        fontSize: 12,
                                        color: AppTheme.skyBlue,
                                        fontWeight: FontWeight.w600,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(width: 8),
                        IconButton(
                          tooltip: 'Theme & Settings',
                          style: IconButton.styleFrom(
                            backgroundColor: AppTheme.cardBg(context),
                            side: BorderSide(color: AppTheme.borderCol(context)),
                          ),
                          onPressed: () => showAppSettingsSheet(context),
                          icon: Icon(Icons.palette_outlined, color: AppTheme.secondaryText(context)),
                        ),
                        const SizedBox(width: 4),
                        IconButton(
                          tooltip: 'Configure Backend URL',
                          style: IconButton.styleFrom(
                            backgroundColor: AppTheme.cardBg(context),
                            side: BorderSide(color: AppTheme.borderCol(context)),
                          ),
                          onPressed: _showServerConfigDialog,
                          icon: Icon(Icons.settings_outlined, color: AppTheme.secondaryText(context)),
                        ),
                      ],
                    ),
                    const SizedBox(height: 16),

                    // Server Health Status Chip
                    Row(
                      children: [
                        InkWell(
                          onTap: _wakeServer,
                          borderRadius: BorderRadius.circular(20),
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                            decoration: BoxDecoration(
                              color: AppTheme.surfaceCard,
                              borderRadius: BorderRadius.circular(20),
                              border: Border.all(
                                color: _serverOnline == true
                                    ? AppTheme.emeraldGreen.withValues(alpha: 0.45)
                                    : _serverOnline == false
                                        ? AppTheme.alertCoral.withValues(alpha: 0.45)
                                        : AppTheme.skyBlue.withValues(alpha: 0.45),
                              ),
                            ),
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(
                                  _serverOnline == true
                                      ? Icons.cloud_done_rounded
                                      : _serverOnline == false
                                          ? Icons.cloud_off_rounded
                                          : Icons.cloud_sync_rounded,
                                  size: 14,
                                  color: _serverOnline == true
                                      ? AppTheme.emeraldGreen
                                      : _serverOnline == false
                                          ? AppTheme.alertCoral
                                          : AppTheme.skyBlue,
                                ),
                                const SizedBox(width: 6),
                                Text(
                                  _serverOnline == true
                                      ? 'Cloud Server Online'
                                      : _serverOnline == false
                                          ? 'Server Offline (Tap to Retry)'
                                          : 'Waking up cloud server...',
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.w600,
                                    color: _serverOnline == true
                                        ? AppTheme.emeraldGreen
                                        : _serverOnline == false
                                            ? AppTheme.alertCoral
                                            : AppTheme.skyBlue,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 18),

                    // Staff & Management Login Card
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(22),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            const Text(
                              'Operations Sign In',
                              style: TextStyle(
                                fontSize: 20,
                                fontWeight: FontWeight.w800,
                                color: AppTheme.textPrimary,
                              ),
                            ),
                            const SizedBox(height: 4),
                            const Text(
                              'Authorized Valet Staff & Management access only',
                              style: TextStyle(fontSize: 12.5, color: AppTheme.textMuted),
                            ),
                            const SizedBox(height: 18),

                            if (_error != null) ...[
                              Container(
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: AppTheme.alertCoral.withValues(alpha: 0.14),
                                  borderRadius: BorderRadius.circular(12),
                                  border: Border.all(color: AppTheme.alertCoral.withValues(alpha: 0.4)),
                                ),
                                child: Row(
                                  children: [
                                    const Icon(Icons.error_outline, color: AppTheme.alertCoral, size: 18),
                                    const SizedBox(width: 8),
                                    Expanded(
                                      child: Text(
                                        _error!,
                                        style: const TextStyle(color: AppTheme.alertCoral, fontSize: 12.5),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              const SizedBox(height: 14),
                            ],

                            TextField(
                              controller: _emailCtrl,
                              keyboardType: TextInputType.emailAddress,
                              decoration: const InputDecoration(
                                labelText: 'Work Email',
                                hintText: 'staff@valetai.com',
                                prefixIcon: Icon(Icons.badge_outlined, size: 20),
                              ),
                            ),
                            const SizedBox(height: 14),

                            TextField(
                              controller: _passCtrl,
                              obscureText: _obscure,
                              decoration: InputDecoration(
                                labelText: 'Password',
                                prefixIcon: const Icon(Icons.lock_outline_rounded, size: 20),
                                suffixIcon: IconButton(
                                  icon: Icon(
                                    _obscure ? Icons.visibility_off_outlined : Icons.visibility_outlined,
                                    size: 20,
                                    color: AppTheme.textMuted,
                                  ),
                                  onPressed: () => setState(() => _obscure = !_obscure),
                                ),
                              ),
                            ),
                            const SizedBox(height: 20),

                            ElevatedButton(
                              onPressed: loading ? null : () => _submit(),
                              child: loading
                                  ? const Row(
                                      mainAxisAlignment: MainAxisAlignment.center,
                                      children: [
                                        SizedBox(
                                          height: 18,
                                          width: 18,
                                          child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                                        ),
                                        SizedBox(width: 10),
                                        Text('Signing In...'),
                                      ],
                                    )
                                  : const Text('Sign In'),
                            ),
                            if (loading && _serverOnline != true) ...[
                              const SizedBox(height: 10),
                              const Text(
                                'Waking up cloud server — first connection may take ~45s.',
                                textAlign: TextAlign.center,
                                style: TextStyle(fontSize: 11, color: AppTheme.textMuted),
                              ),
                            ],
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 18),

                    // Quick Demo Buttons strictly in debug/development mode only
                    if (kDebugMode) ...[
                      Card(
                        child: Padding(
                          padding: const EdgeInsets.all(16),
                          child: Column(
                            children: [
                              const Row(
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: [
                                  Icon(Icons.flash_on_rounded, size: 16, color: AppTheme.amberWarning),
                                  SizedBox(width: 6),
                                  Text(
                                    'Debug Quick Role Access',
                                    style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 12),
                              Row(
                                children: [
                                  Expanded(
                                    child: _RoleLoginButton(
                                      label: 'Valet Staff',
                                      subtitle: 'Debug Staff Login',
                                      icon: Icons.directions_car_rounded,
                                      color: AppTheme.skyBlue,
                                      onTap: loading ? null : () => _submit('staff@valetai.com', 'staff123'),
                                    ),
                                  ),
                                  const SizedBox(width: 10),
                                  Expanded(
                                    child: _RoleLoginButton(
                                      label: 'Management',
                                      subtitle: 'Debug Admin Login',
                                      icon: Icons.admin_panel_settings_rounded,
                                      color: AppTheme.emeraldGreen,
                                      onTap: loading ? null : () => _submit('admin@valetai.com', 'admin123'),
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ),
                    ],
                    const SizedBox(height: 12),
                    Text(
                      'Authorized Staff & Management sign in here. Vehicle GPS Beacon requires active staff authentication. Customers receive web tickets via SMS/WhatsApp.',
                      textAlign: TextAlign.center,
                      style: TextStyle(fontSize: 11, color: AppTheme.mutedCol(context)),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _RoleLoginButton extends StatelessWidget {
  final String label;
  final String subtitle;
  final IconData icon;
  final Color color;
  final VoidCallback? onTap;

  const _RoleLoginButton({
    required this.label,
    required this.subtitle,
    required this.icon,
    required this.color,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: color.withValues(alpha: 0.12),
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 10),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: color.withValues(alpha: 0.35)),
          ),
          child: Column(
            children: [
              Icon(icon, size: 22, color: color),
              const SizedBox(height: 5),
              Text(
                label,
                style: TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: color),
              ),
              Text(
                subtitle,
                style: const TextStyle(fontSize: 10, color: AppTheme.textMuted),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
