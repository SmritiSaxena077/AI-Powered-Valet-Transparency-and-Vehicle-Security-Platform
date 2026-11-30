import 'package:flutter/material.dart';
import '../../core/app_theme.dart';

class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppTheme.bgCanvas,
      appBar: AppBar(
        leading: IconButton(
          icon: const Icon(Icons.arrow_back_ios_new_rounded, size: 20),
          onPressed: () => Navigator.pop(context),
        ),
        title: const Text(
          'Settings',
          style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: AppTheme.darkNavy),
        ),
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
        child: Column(
          children: [
            Container(
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(20),
                border: Border.all(color: AppTheme.borderLight),
                boxShadow: AppTheme.cardShadow,
              ),
              child: Column(
                children: [
                  _settingItem(icon: Icons.tune_rounded, title: 'App Preferences', onTap: () {}),
                  _divider(),
                  _settingItem(icon: Icons.security_rounded, title: 'Security Settings', onTap: () {}),
                  _divider(),
                  _settingItem(icon: Icons.location_on_outlined, title: 'Location Permissions', onTap: () {}),
                  _divider(),
                  _settingItem(
                    icon: Icons.language_rounded,
                    title: 'Language',
                    trailingText: 'English',
                    onTap: () {},
                  ),
                  _divider(),
                  _settingItem(icon: Icons.info_outline_rounded, title: 'About AI Valet', onTap: () {}),
                  _divider(),
                  _settingItem(icon: Icons.description_outlined, title: 'Terms & Conditions', onTap: () {}),
                  _divider(),
                  _settingItem(icon: Icons.privacy_tip_outlined, title: 'Privacy Policy', onTap: () {}),
                ],
              ),
            ),
            const SizedBox(height: 40),

            // City Skyline Silhouette Footer
            Opacity(
              opacity: 0.35,
              child: Image.asset(
                'assets/images/smart-garage.jpg',
                height: 120,
                width: double.infinity,
                fit: BoxFit.cover,
                errorBuilder: (_, __, ___) => const SizedBox(),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _settingItem({
    required IconData icon,
    required String title,
    String? trailingText,
    required VoidCallback onTap,
  }) {
    return ListTile(
      leading: Icon(icon, color: AppTheme.electricBlue, size: 22),
      title: Text(
        title,
        style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: AppTheme.darkNavy),
      ),
      trailing: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (trailingText != null)
            Text(
              trailingText,
              style: const TextStyle(fontSize: 13, color: AppTheme.textMuted),
            ),
          const SizedBox(width: 6),
          const Icon(Icons.arrow_forward_ios_rounded, size: 14, color: AppTheme.textMuted),
        ],
      ),
      onTap: onTap,
    );
  }

  Widget _divider() {
    return const Divider(height: 1, color: AppTheme.borderLight, indent: 56);
  }
}
