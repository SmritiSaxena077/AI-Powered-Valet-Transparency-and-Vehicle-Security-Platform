import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/api_config.dart';
import '../../core/app_theme.dart';
import '../../providers/auth_provider.dart';
import '../../services/api_service.dart';
import '../tracking/vehicle_gps_tracker_screen.dart';
import 'register_screen.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> with SingleTickerProviderStateMixin {
  final _emailCtrl = TextEditingController();
  final _passCtrl = TextEditingController();
  bool _obscure = true;
  String? _error;
  bool? _serverOnline; // null = waking/checking, true = ready, false = unreachable
  late AnimationController _animCtrl;
  late Animation<double> _fadeAnim;

  @override
  void initState() {
    super.initState();
    _animCtrl = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 700),
    )..forward();
    _fadeAnim = CurvedAnimation(parent: _animCtrl, curve: Curves.easeOut);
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
    _animCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit([String? demoEmail, String? demoPass]) async {
    setState(() => _error = null);
    final email = demoEmail ?? _emailCtrl.text.trim();
    final pass = demoPass ?? _passCtrl.text;

    if (email.isEmpty || pass.isEmpty) {
      setState(() => _error = 'Please enter email and password.');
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
        backgroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        title: const Row(
          children: [
            Icon(Icons.settings_ethernet, color: AppTheme.darkNavy),
            SizedBox(width: 8),
            Text(
              'Backend & Maps Config',
              style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold, color: AppTheme.darkNavy),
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
            style: ElevatedButton.styleFrom(
              backgroundColor: AppTheme.darkNavy,
              foregroundColor: Colors.white,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            ),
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
        decoration: const BoxDecoration(
          gradient: AppTheme.pageBackgroundGradient,
        ),
        child: SafeArea(
          child: FadeTransition(
            opacity: _fadeAnim,
            child: Center(
              child: SingleChildScrollView(
                padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 16),
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 420),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      // Header Row
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Row(
                            children: [
                              Container(
                                width: 44,
                                height: 44,
                                decoration: BoxDecoration(
                                  color: AppTheme.darkNavy,
                                  borderRadius: BorderRadius.circular(14),
                                  boxShadow: [
                                    BoxShadow(
                                      color: AppTheme.darkNavy.withOpacity(0.18),
                                      blurRadius: 10,
                                      offset: const Offset(0, 4),
                                    ),
                                  ],
                                ),
                                child: const Icon(
                                  Icons.directions_car_filled_rounded,
                                  color: Colors.white,
                                  size: 24,
                                ),
                              ),
                              const SizedBox(width: 12),
                              const Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    'AI Valet',
                                    style: TextStyle(
                                      fontSize: 22,
                                      fontWeight: FontWeight.w800,
                                      color: AppTheme.darkNavy,
                                      letterSpacing: -0.3,
                                    ),
                                  ),
                                  Text(
                                    'Smart. Secure. Transparent.',
                                    style: TextStyle(
                                      fontSize: 12,
                                      color: AppTheme.textMuted,
                                      fontWeight: FontWeight.w500,
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                          IconButton(
                            tooltip: 'Configure Backend URL',
                            style: IconButton.styleFrom(
                              backgroundColor: Colors.white,
                              elevation: 1,
                              shadowColor: Colors.black.withOpacity(0.08),
                            ),
                            onPressed: _showServerConfigDialog,
                            icon: const Icon(Icons.settings_outlined, color: AppTheme.slateNavy),
                          ),
                        ],
                      ),
                      const SizedBox(height: 14),

                      // Live Server Status Pill
                      Row(
                        children: [
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                            decoration: BoxDecoration(
                              color: _serverOnline == true
                                  ? const Color(0xFFECFDF5)
                                  : _serverOnline == false
                                      ? AppTheme.softRedWash
                                      : AppTheme.softBlueWash,
                              borderRadius: BorderRadius.circular(20),
                              border: Border.all(
                                color: _serverOnline == true
                                    ? AppTheme.emeraldGreen.withValues(alpha: 0.4)
                                    : _serverOnline == false
                                        ? AppTheme.alertCoral.withValues(alpha: 0.3)
                                        : AppTheme.skyBlue.withValues(alpha: 0.4),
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
                                          : AppTheme.electricBlue,
                                ),
                                const SizedBox(width: 6),
                                Text(
                                  _serverOnline == true
                                      ? 'Cloud Server Online'
                                      : _serverOnline == false
                                          ? 'Server Unreachable (Tap ⚙️)'
                                          : 'Waking up cloud server...',
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.w600,
                                    color: _serverOnline == true
                                        ? AppTheme.emeraldGreen
                                        : _serverOnline == false
                                            ? AppTheme.alertCoral
                                            : AppTheme.electricBlue,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 14),

                      // Sign In Card
                      Container(
                        decoration: BoxDecoration(
                          color: Colors.white,
                          borderRadius: BorderRadius.circular(24),
                          border: Border.all(color: AppTheme.borderLight),
                          boxShadow: AppTheme.cardShadow,
                        ),
                        padding: const EdgeInsets.all(24),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            const Text(
                              'Sign In',
                              style: TextStyle(
                                fontSize: 22,
                                fontWeight: FontWeight.w800,
                                color: AppTheme.darkNavy,
                              ),
                            ),
                            const SizedBox(height: 4),
                            const Text(
                              'Enter your credentials to manage your vehicle',
                              style: TextStyle(
                                fontSize: 13,
                                color: AppTheme.textMuted,
                              ),
                            ),
                            const SizedBox(height: 20),

                            if (_error != null) ...[
                              Container(
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: AppTheme.softRedWash,
                                  borderRadius: BorderRadius.circular(12),
                                  border: Border.all(color: AppTheme.alertCoral.withOpacity(0.3)),
                                ),
                                child: Row(
                                  children: [
                                    const Icon(Icons.error_outline, color: AppTheme.alertCoral, size: 20),
                                    const SizedBox(width: 8),
                                    Expanded(
                                      child: Text(
                                        _error!,
                                        style: const TextStyle(
                                          color: AppTheme.alertCoral,
                                          fontSize: 13,
                                          fontWeight: FontWeight.w500,
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              const SizedBox(height: 16),
                            ],

                            TextField(
                              controller: _emailCtrl,
                              keyboardType: TextInputType.emailAddress,
                              decoration: const InputDecoration(
                                labelText: 'Email Address',
                                hintText: 'name@example.com',
                                prefixIcon: Icon(Icons.mail_outline_rounded, size: 20),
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
                            const SizedBox(height: 22),

                            ElevatedButton(
                              onPressed: loading ? null : () => _submit(),
                              style: ElevatedButton.styleFrom(
                                backgroundColor: AppTheme.darkNavy,
                                foregroundColor: Colors.white,
                                padding: const EdgeInsets.symmetric(vertical: 16),
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(16),
                                ),
                                elevation: 2,
                                shadowColor: AppTheme.darkNavy.withOpacity(0.2),
                              ),
                              child: loading
                                  ? const Row(
                                      mainAxisAlignment: MainAxisAlignment.center,
                                      children: [
                                        SizedBox(
                                          height: 18,
                                          width: 18,
                                          child: CircularProgressIndicator(
                                            strokeWidth: 2,
                                            color: Colors.white,
                                          ),
                                        ),
                                        SizedBox(width: 10),
                                        Text(
                                          'Connecting...',
                                          style: TextStyle(
                                            fontSize: 15,
                                            fontWeight: FontWeight.w600,
                                          ),
                                        ),
                                      ],
                                    )
                                  : const Text(
                                      'Sign In',
                                      style: TextStyle(
                                        fontSize: 16,
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                            ),
                            if (loading && _serverOnline != true) ...[
                              const SizedBox(height: 10),
                              const Text(
                                'Waking up cloud server — first connection may take ~45 seconds.',
                                textAlign: TextAlign.center,
                                style: TextStyle(fontSize: 11, color: AppTheme.textMuted),
                              ),
                            ],
                            const SizedBox(height: 14),

                            Row(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: [
                                const Text(
                                  "Don't have an account? ",
                                  style: TextStyle(fontSize: 13, color: AppTheme.textMuted),
                                ),
                                GestureDetector(
                                  onTap: () {
                                    Navigator.push(
                                      context,
                                      MaterialPageRoute(builder: (_) => const RegisterScreen()),
                                    );
                                  },
                                  child: const Text(
                                    'Register',
                                    style: TextStyle(
                                      fontSize: 13,
                                      fontWeight: FontWeight.w700,
                                      color: AppTheme.electricBlue,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 24),

                      // Demo Evaluation Section
                      Container(
                        padding: const EdgeInsets.all(18),
                        decoration: BoxDecoration(
                          color: Colors.white.withOpacity(0.85),
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(color: AppTheme.borderLight),
                        ),
                        child: Column(
                          children: [
                            const Row(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: [
                                Icon(Icons.flash_on_rounded, size: 16, color: AppTheme.amberWarning),
                                SizedBox(width: 6),
                                Text(
                                  'One-Click Instant Demo Login',
                                  style: TextStyle(
                                    color: AppTheme.slateNavy,
                                    fontSize: 12,
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 12),
                            Row(
                              children: [
                                Expanded(
                                  child: _DemoButton(
                                    label: 'Customer',
                                    icon: Icons.person_rounded,
                                    color: AppTheme.electricBlue,
                                    onTap: loading
                                        ? null
                                        : () => _submit('john@example.com', 'customer123'),
                                  ),
                                ),
                                const SizedBox(width: 8),
                                Expanded(
                                  child: _DemoButton(
                                    label: 'Valet Staff',
                                    icon: Icons.badge_rounded,
                                    color: const Color(0xFF6366F1),
                                    onTap: loading
                                        ? null
                                        : () => _submit('staff@valetai.com', 'staff123'),
                                  ),
                                ),
                                const SizedBox(width: 8),
                                Expanded(
                                  child: _DemoButton(
                                    label: 'Admin',
                                    icon: Icons.admin_panel_settings_rounded,
                                    color: const Color(0xFF0F766E),
                                    onTap: loading
                                        ? null
                                        : () => _submit('admin@valetai.com', 'admin123'),
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 16),

                      // Dedicated Phone GPS Tracker Mode Button
                      OutlinedButton.icon(
                        style: OutlinedButton.styleFrom(
                          backgroundColor: Colors.white,
                          foregroundColor: AppTheme.darkNavy,
                          side: const BorderSide(color: AppTheme.skyBlue, width: 1.2),
                          padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 16),
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                        ),
                        onPressed: () {
                          Navigator.push(
                            context,
                            MaterialPageRoute(builder: (_) => const VehicleGpsTrackerScreen()),
                          );
                        },
                        icon: const Icon(Icons.satellite_alt_rounded, color: AppTheme.electricBlue),
                        label: const Text(
                          '📱 Open Vehicle GPS Beacon Mode',
                          style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13),
                        ),
                      ),
                      const SizedBox(height: 16),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _DemoButton extends StatelessWidget {
  final String label;
  final IconData icon;
  final Color color;
  final VoidCallback? onTap;

  const _DemoButton({
    required this.label,
    required this.icon,
    required this.color,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: color.withOpacity(0.08),
      borderRadius: BorderRadius.circular(12),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 6),
          child: Column(
            children: [
              Icon(icon, size: 20, color: color),
              const SizedBox(height: 4),
              Text(
                label,
                textAlign: TextAlign.center,
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                  color: color,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
