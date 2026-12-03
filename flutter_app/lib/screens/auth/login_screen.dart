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
  // Quick Role Access state: 'valet_staff' or 'super_admin'
  String _selectedRole = 'valet_staff';
  // Inside Valet Staff: false = Sign In, true = Register
  bool _isRegisterMode = false;

  final _emailCtrl = TextEditingController();
  final _passCtrl = TextEditingController();

  // Valet Staff Registration controllers
  final _regNameCtrl = TextEditingController();
  final _regEmailCtrl = TextEditingController();
  final _regPhoneCtrl = TextEditingController();
  final _regEmpIdCtrl = TextEditingController();
  final _regPassCtrl = TextEditingController();
  final _regConfirmCtrl = TextEditingController();

  bool _obscureLogin = true;
  bool _obscureReg = true;
  String? _error;
  String? _successMsg;
  bool? _serverOnline;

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
    _regNameCtrl.dispose();
    _regEmailCtrl.dispose();
    _regPhoneCtrl.dispose();
    _regEmpIdCtrl.dispose();
    _regPassCtrl.dispose();
    _regConfirmCtrl.dispose();
    super.dispose();
  }

  Future<void> _submitSignIn() async {
    setState(() {
      _error = null;
      _successMsg = null;
    });
    final email = _emailCtrl.text.trim();
    final pass = _passCtrl.text;

    if (email.isEmpty || pass.isEmpty) {
      setState(() => _error = 'Please enter email and password.');
      return;
    }

    try {
      await context.read<AuthProvider>().login(email, pass, portal: _selectedRole);
      if (mounted) {
        Navigator.of(context).popUntil((route) => route.isFirst);
      }
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    }
  }

  Future<void> _submitStaffRegister() async {
    setState(() {
      _error = null;
      _successMsg = null;
    });
    final name = _regNameCtrl.text.trim();
    final email = _regEmailCtrl.text.trim();
    final phone = _regPhoneCtrl.text.trim();
    final empId = _regEmpIdCtrl.text.trim();
    final pass = _regPassCtrl.text;
    final confirm = _regConfirmCtrl.text;

    if (name.length < 2 || email.isEmpty || phone.length < 6 || empId.length < 2) {
      setState(() => _error = 'Please fill Full Name, Email, Phone Number, and Employee ID.');
      return;
    }
    if (pass.length < 6) {
      setState(() => _error = 'Password must be at least 6 characters.');
      return;
    }
    if (pass != confirm) {
      setState(() => _error = 'Password and Confirm Password do not match.');
      return;
    }

    try {
      final res = await context.read<AuthProvider>().registerValetStaff(
        fullName: name,
        email: email,
        phone: phone,
        employeeId: empId,
        password: pass,
        confirmPassword: confirm,
      );
      if (!mounted) return;
      if (res['access_token'] != null && res['access_token'].toString().isNotEmpty) {
        Navigator.of(context).popUntil((route) => route.isFirst);
      } else {
        setState(() {
          _successMsg = (res['message'] ?? 'Registered! Pending Super Admin approval.').toString();
          _isRegisterMode = false;
          _emailCtrl.text = email;
          _passCtrl.clear();
          _regPassCtrl.clear();
          _regConfirmCtrl.clear();
        });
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
        backgroundColor: AppTheme.cardBg(ctx),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(20),
          side: BorderSide(color: AppTheme.borderCol(ctx)),
        ),
        title: const Row(
          children: [
            Icon(Icons.settings_ethernet, color: AppTheme.skyBlue),
            SizedBox(width: 8),
            Text('Backend & Maps Config', style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold)),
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
                  ActionChip(label: const Text('Render Cloud', style: TextStyle(fontSize: 11)), onPressed: () => ctrl.text = ApiConfig.renderCloudUrl),
                  ActionChip(label: const Text('Android Emulator', style: TextStyle(fontSize: 11)), onPressed: () => ctrl.text = ApiConfig.emulatorUrl),
                  ActionChip(label: const Text('Localhost', style: TextStyle(fontSize: 11)), onPressed: () => ctrl.text = ApiConfig.localhostUrl),
                ],
              ),
              const SizedBox(height: 12),
              TextField(controller: ctrl, decoration: const InputDecoration(labelText: 'Backend API URL', prefixIcon: Icon(Icons.link, size: 20))),
              const SizedBox(height: 12),
              TextField(controller: mapsCtrl, decoration: const InputDecoration(labelText: 'Google Maps API Key', prefixIcon: Icon(Icons.map_outlined, size: 20))),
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
            child: const Text('Reset Default'),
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
    ctrl.dispose();
    mapsCtrl.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final loading = context.watch<AuthProvider>().isLoading;
    final isStaffPortal = _selectedRole == 'valet_staff';

    return Scaffold(
      body: Container(
        decoration: AppTheme.isDark(context)
            ? const BoxDecoration(gradient: AppTheme.pageBackgroundGradient)
            : BoxDecoration(color: Theme.of(context).scaffoldBackgroundColor),
        child: SafeArea(
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 440),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    // Header Brand Row
                    Row(
                      children: [
                        Container(
                          padding: const EdgeInsets.all(11),
                          decoration: BoxDecoration(
                            color: AppTheme.electricBlue,
                            borderRadius: BorderRadius.circular(14),
                            boxShadow: AppTheme.cardShadow,
                          ),
                          child: const Icon(Icons.directions_car_filled, color: Colors.white, size: 26),
                        ),
                        const SizedBox(width: 12),
                        const Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text('AI Valet Pro', style: TextStyle(fontSize: 22, fontWeight: FontWeight.w800, letterSpacing: -0.4)),
                              Text('Smart. Secure. Transparent.', style: TextStyle(fontSize: 12, color: AppTheme.skyBlue, fontWeight: FontWeight.w600)),
                            ],
                          ),
                        ),
                        IconButton(
                          tooltip: 'Theme & Settings',
                          onPressed: () => showAppSettingsSheet(context),
                          icon: const Icon(Icons.palette_outlined),
                        ),
                        IconButton(
                          tooltip: 'Server Config',
                          onPressed: _showServerConfigDialog,
                          icon: const Icon(Icons.settings_outlined),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),

                    // Cloud Server Status Chip
                    Row(
                      children: [
                        InkWell(
                          onTap: _wakeServer,
                          borderRadius: BorderRadius.circular(20),
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                            decoration: BoxDecoration(
                              color: AppTheme.cardBg(context),
                              borderRadius: BorderRadius.circular(20),
                              border: Border.all(
                                color: _serverOnline == true
                                    ? AppTheme.emeraldGreen.withValues(alpha: 0.5)
                                    : _serverOnline == false
                                        ? AppTheme.alertCoral.withValues(alpha: 0.5)
                                        : AppTheme.skyBlue.withValues(alpha: 0.5),
                              ),
                            ),
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(
                                  _serverOnline == true ? Icons.cloud_done_rounded : (_serverOnline == false ? Icons.cloud_off_rounded : Icons.cloud_sync_rounded),
                                  size: 14,
                                  color: _serverOnline == true ? AppTheme.emeraldGreen : (_serverOnline == false ? AppTheme.alertCoral : AppTheme.skyBlue),
                                ),
                                const SizedBox(width: 6),
                                Text(
                                  _serverOnline == true ? 'Cloud Server Online' : (_serverOnline == false ? 'Server Offline (Tap to Retry)' : 'Connecting to Server...'),
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.w600,
                                    color: _serverOnline == true ? AppTheme.emeraldGreen : (_serverOnline == false ? AppTheme.alertCoral : AppTheme.skyBlue),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 16),

                    // Quick Role Access Section
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(14),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Row(
                              children: [
                                Icon(Icons.verified_user_outlined, size: 16, color: AppTheme.skyBlue),
                                SizedBox(width: 6),
                                Text('Quick Role Access', style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w800)),
                              ],
                            ),
                            const SizedBox(height: 10),
                            Row(
                              children: [
                                Expanded(
                                  child: _RoleSelectorTile(
                                    label: 'Valet Staff',
                                    subtitle: 'Sign In or Register',
                                    icon: Icons.badge_rounded,
                                    color: AppTheme.skyBlue,
                                    selected: isStaffPortal,
                                    onTap: () => setState(() {
                                      _selectedRole = 'valet_staff';
                                      _error = null;
                                      _successMsg = null;
                                    }),
                                  ),
                                ),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: _RoleSelectorTile(
                                    label: 'Management',
                                    subtitle: 'Super Admin Only',
                                    icon: Icons.admin_panel_settings_rounded,
                                    color: AppTheme.emeraldGreen,
                                    selected: !isStaffPortal,
                                    onTap: () => setState(() {
                                      _selectedRole = 'super_admin';
                                      _isRegisterMode = false;
                                      _error = null;
                                      _successMsg = null;
                                    }),
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 14),

                    // Main Auth Card
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(20),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Text(
                              isStaffPortal
                                  ? (_isRegisterMode ? 'Valet Staff Registration' : 'Valet Staff Sign In')
                                  : 'Management Portal Sign In',
                              style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w800),
                            ),
                            const SizedBox(height: 4),
                            Text(
                              isStaffPortal
                                  ? (_isRegisterMode
                                      ? 'Create your individual valet employee account'
                                      : 'Enter your registered employee credentials')
                                  : 'Restricted strictly to Super Admin (Smriti Saxena)',
                              style: TextStyle(fontSize: 12, color: AppTheme.mutedCol(context)),
                            ),

                            // Sign In | Register tabs strictly under Valet Staff only
                            if (isStaffPortal) ...[
                              const SizedBox(height: 14),
                              SegmentedButton<bool>(
                                segments: const [
                                  ButtonSegment(value: false, label: Text('Sign In'), icon: Icon(Icons.login_rounded, size: 16)),
                                  ButtonSegment(value: true, label: Text('Register'), icon: Icon(Icons.person_add_alt_1_rounded, size: 16)),
                                ],
                                selected: {_isRegisterMode},
                                onSelectionChanged: (s) => setState(() {
                                  _isRegisterMode = s.first;
                                  _error = null;
                                }),
                              ),
                            ],
                            const SizedBox(height: 16),

                            if (_error != null) ...[
                              Container(
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: AppTheme.alertCoral.withValues(alpha: 0.14),
                                  borderRadius: BorderRadius.circular(12),
                                  border: Border.all(color: AppTheme.alertCoral.withValues(alpha: 0.5)),
                                ),
                                child: Text(_error!, style: const TextStyle(color: AppTheme.alertCoral, fontSize: 12.5)),
                              ),
                              const SizedBox(height: 12),
                            ],

                            if (_successMsg != null) ...[
                              Container(
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: AppTheme.emeraldGreen.withValues(alpha: 0.14),
                                  borderRadius: BorderRadius.circular(12),
                                  border: Border.all(color: AppTheme.emeraldGreen.withValues(alpha: 0.5)),
                                ),
                                child: Text(_successMsg!, style: const TextStyle(color: AppTheme.emeraldGreen, fontSize: 12.5)),
                              ),
                              const SizedBox(height: 12),
                            ],

                            if (isStaffPortal && _isRegisterMode) ...[
                              TextField(
                                controller: _regNameCtrl,
                                decoration: const InputDecoration(labelText: 'Full Name *', prefixIcon: Icon(Icons.person_outline, size: 20)),
                              ),
                              const SizedBox(height: 10),
                              TextField(
                                controller: _regEmailCtrl,
                                keyboardType: TextInputType.emailAddress,
                                decoration: const InputDecoration(labelText: 'Email Address *', prefixIcon: Icon(Icons.email_outlined, size: 20)),
                              ),
                              const SizedBox(height: 10),
                              TextField(
                                controller: _regPhoneCtrl,
                                keyboardType: TextInputType.phone,
                                decoration: const InputDecoration(labelText: 'Phone Number *', prefixIcon: Icon(Icons.phone_android_outlined, size: 20)),
                              ),
                              const SizedBox(height: 10),
                              TextField(
                                controller: _regEmpIdCtrl,
                                textCapitalization: TextCapitalization.characters,
                                decoration: const InputDecoration(labelText: 'Employee ID (e.g. EMP-101) *', prefixIcon: Icon(Icons.badge_outlined, size: 20)),
                              ),
                              const SizedBox(height: 10),
                              TextField(
                                controller: _regPassCtrl,
                                obscureText: _obscureReg,
                                decoration: InputDecoration(
                                  labelText: 'Password (min 6 chars) *',
                                  prefixIcon: const Icon(Icons.lock_outline_rounded, size: 20),
                                  suffixIcon: IconButton(
                                    icon: Icon(_obscureReg ? Icons.visibility_off_outlined : Icons.visibility_outlined, size: 20),
                                    onPressed: () => setState(() => _obscureReg = !_obscureReg),
                                  ),
                                ),
                              ),
                              const SizedBox(height: 10),
                              TextField(
                                controller: _regConfirmCtrl,
                                obscureText: _obscureReg,
                                decoration: const InputDecoration(labelText: 'Confirm Password *', prefixIcon: Icon(Icons.lock_reset_rounded, size: 20)),
                              ),
                              const SizedBox(height: 18),
                              ElevatedButton(
                                onPressed: loading ? null : _submitStaffRegister,
                                child: loading
                                    ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                                    : const Text('Register Valet Staff Account'),
                              ),
                            ] else ...[
                              TextField(
                                controller: _emailCtrl,
                                keyboardType: TextInputType.emailAddress,
                                decoration: InputDecoration(
                                  labelText: isStaffPortal ? 'Employee Email' : 'Super Admin Email',
                                  prefixIcon: const Icon(Icons.email_outlined, size: 20),
                                ),
                              ),
                              const SizedBox(height: 12),
                              TextField(
                                controller: _passCtrl,
                                obscureText: _obscureLogin,
                                decoration: InputDecoration(
                                  labelText: 'Password',
                                  prefixIcon: const Icon(Icons.lock_outline_rounded, size: 20),
                                  suffixIcon: IconButton(
                                    icon: Icon(_obscureLogin ? Icons.visibility_off_outlined : Icons.visibility_outlined, size: 20),
                                    onPressed: () => setState(() => _obscureLogin = !_obscureLogin),
                                  ),
                                ),
                              ),
                              const SizedBox(height: 18),
                              ElevatedButton(
                                onPressed: loading ? null : _submitSignIn,
                                child: loading
                                    ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                                    : Text(isStaffPortal ? 'Sign In as Valet Staff' : 'Sign In to Management'),
                              ),
                            ],
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 14),
                    Text(
                      'Customers receive digital ticket & live status links via SMS/WhatsApp without installing any app.',
                      textAlign: TextAlign.center,
                      style: TextStyle(fontSize: 11.5, color: AppTheme.mutedCol(context)),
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

class _RoleSelectorTile extends StatelessWidget {
  final String label;
  final String subtitle;
  final IconData icon;
  final Color color;
  final bool selected;
  final VoidCallback onTap;

  const _RoleSelectorTile({
    required this.label,
    required this.subtitle,
    required this.icon,
    required this.color,
    required this.selected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: selected ? color.withValues(alpha: 0.18) : Colors.transparent,
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 10),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(14),
            border: Border.all(
              color: selected ? color : AppTheme.borderCol(context),
              width: selected ? 1.6 : 1.0,
            ),
          ),
          child: Column(
            children: [
              Icon(icon, size: 22, color: selected ? color : AppTheme.mutedCol(context)),
              const SizedBox(height: 5),
              Text(label, style: TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: selected ? color : AppTheme.primaryText(context))),
              Text(subtitle, style: TextStyle(fontSize: 10, color: AppTheme.mutedCol(context))),
            ],
          ),
        ),
      ),
    );
  }
}
