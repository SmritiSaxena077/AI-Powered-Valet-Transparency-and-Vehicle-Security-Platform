import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../core/api_config.dart';
import '../core/app_theme.dart';
import '../providers/auth_provider.dart';
import '../providers/theme_provider.dart';
import '../services/api_service.dart';

Future<void> showAppSettingsSheet(BuildContext context) async {
  await showModalBottomSheet(
    context: context,
    backgroundColor: AppTheme.cardBg(context),
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
    ),
    builder: (ctx) {
      bool checking = false;
      String? healthMsg;
      return StatefulBuilder(
        builder: (ctx, setSheetState) {
          final themeProv = ctx.watch<ThemeProvider>();
          final authProv = ctx.watch<AuthProvider>();
          return Padding(
            padding: const EdgeInsets.fromLTRB(20, 16, 20, 28),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text('Application Settings', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
                    IconButton(onPressed: () => Navigator.pop(ctx), icon: const Icon(Icons.close)),
                  ],
                ),
                const SizedBox(height: 8),
                SwitchListTile.adaptive(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Dark Theme', style: TextStyle(fontWeight: FontWeight.w700)),
                  subtitle: Text(
                    themeProv.isDark ? 'Deep Navy Operations Theme' : 'Clean Light Operations Theme',
                    style: TextStyle(fontSize: 12, color: AppTheme.mutedCol(ctx)),
                  ),
                  secondary: Icon(themeProv.isDark ? Icons.dark_mode_rounded : Icons.light_mode_rounded, color: AppTheme.skyBlue),
                  value: themeProv.isDark,
                  onChanged: (v) => themeProv.setDarkMode(v),
                ),
                const Divider(),
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.cloud_done_outlined, color: AppTheme.emeraldGreen),
                  title: const Text('Backend Server', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13.5)),
                  subtitle: Text(ApiConfig.baseUrl, style: TextStyle(fontSize: 11.5, color: AppTheme.mutedCol(ctx))),
                  trailing: checking
                      ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                      : TextButton(
                          onPressed: () async {
                            setSheetState(() => checking = true);
                            final ok = await ApiService.warmUpBackend();
                            setSheetState(() {
                              checking = false;
                              healthMsg = ok ? 'Server reachable & healthy.' : 'Server unavailable or waking up.';
                            });
                          },
                          child: const Text('Test'),
                        ),
                ),
                if (healthMsg != null)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Text(healthMsg!, style: const TextStyle(fontSize: 12, color: AppTheme.skyBlue)),
                  ),
                if (authProv.isAuthenticated) ...[
                  const SizedBox(height: 6),
                  SizedBox(
                    width: double.infinity,
                    child: OutlinedButton.icon(
                      icon: const Icon(Icons.logout_rounded, color: AppTheme.alertCoral),
                      label: const Text('Sign Out', style: TextStyle(color: AppTheme.alertCoral)),
                      onPressed: () {
                        Navigator.pop(ctx);
                        authProv.logout();
                      },
                    ),
                  ),
                ],
              ],
            ),
          );
        },
      );
    },
  );
}
