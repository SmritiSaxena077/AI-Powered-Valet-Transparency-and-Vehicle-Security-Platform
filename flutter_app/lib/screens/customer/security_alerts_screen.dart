import 'package:flutter/material.dart';
import '../../core/app_theme.dart';
import '../../services/api_service.dart';
import '../tracking/live_map_screen.dart';

class SecurityAlertsScreen extends StatefulWidget {
  const SecurityAlertsScreen({super.key});

  @override
  State<SecurityAlertsScreen> createState() => _SecurityAlertsScreenState();
}

class _SecurityAlertsScreenState extends State<SecurityAlertsScreen> {
  List<dynamic> _alerts = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _fetchAlerts();
  }

  Future<void> _fetchAlerts() async {
    try {
      final list = await ApiService.getSecurityAlerts();
      if (mounted) setState(() => _alerts = list);
    } catch (_) {}
    if (mounted) setState(() => _loading = false);
  }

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
          'Security Alerts',
          style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: AppTheme.darkNavy),
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh, color: AppTheme.darkNavy),
            onPressed: _fetchAlerts,
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : SingleChildScrollView(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // Hero Card (Coral / Red Alert Gradient)
                  Container(
                    decoration: BoxDecoration(
                      gradient: AppTheme.alertHeroGradient,
                      borderRadius: BorderRadius.circular(24),
                      border: Border.all(color: const Color(0xFFFECACA), width: 1.5),
                      boxShadow: AppTheme.cardShadow,
                    ),
                    padding: const EdgeInsets.all(20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Container(
                              padding: const EdgeInsets.all(8),
                              decoration: const BoxDecoration(
                                color: AppTheme.alertCoral,
                                shape: BoxShape.circle,
                              ),
                              child: const Icon(Icons.priority_high, color: Colors.white, size: 18),
                            ),
                            const SizedBox(width: 12),
                            const Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'Suspicious Activity Detected!',
                                  style: TextStyle(
                                    fontSize: 15,
                                    fontWeight: FontWeight.w800,
                                    color: AppTheme.darkNavy,
                                  ),
                                ),
                                Text(
                                  '2 min ago • Speed anomaly',
                                  style: TextStyle(fontSize: 12, color: AppTheme.textMuted),
                                ),
                              ],
                            ),
                          ],
                        ),
                        const SizedBox(height: 16),

                        // Car Image Preview inside Alert Card
                        Container(
                          height: 140,
                          width: double.infinity,
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(16),
                            image: const DecorationImage(
                              image: AssetImage('assets/images/hero-valet-car.jpg'),
                              fit: BoxFit.cover,
                            ),
                          ),
                        ),
                        const SizedBox(height: 16),

                        // View Details Button
                        Align(
                          alignment: Alignment.centerRight,
                          child: InkWell(
                            onTap: () {
                              if (_alerts.isNotEmpty && _alerts.first['ticket_id'] != null) {
                                Navigator.push(
                                  context,
                                  MaterialPageRoute(
                                    builder: (_) => LiveMapScreen(
                                      ticketId: _alerts.first['ticket_id'],
                                      ticketUuid: 'Ticket #${_alerts.first['ticket_id']}',
                                    ),
                                  ),
                                );
                              }
                            },
                            child: const Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Text(
                                  'View Details',
                                  style: TextStyle(
                                    fontSize: 14,
                                    fontWeight: FontWeight.bold,
                                    color: AppTheme.darkNavy,
                                  ),
                                ),
                                SizedBox(width: 6),
                                Icon(Icons.arrow_forward_rounded, size: 16, color: AppTheme.darkNavy),
                              ],
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 24),

                  // Recent Alerts Section Header
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text(
                        'Recent Alerts',
                        style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: AppTheme.darkNavy),
                      ),
                      TextButton(
                        onPressed: () {},
                        child: const Text('See All ->', style: TextStyle(color: AppTheme.textMuted, fontSize: 13)),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),

                  // Sample / Real Alerts Items
                  _buildAlertTile(
                    icon: Icons.check_circle_rounded,
                    iconBg: AppTheme.emeraldGreen.withValues(alpha: 0.12),
                    iconColor: AppTheme.emeraldGreen,
                    title: 'Vehicle Safe',
                    subtitle: 'No threats detected • 1h ago',
                  ),
                  const SizedBox(height: 12),
                  _buildAlertTile(
                    icon: Icons.info_rounded,
                    iconBg: AppTheme.electricBlue.withValues(alpha: 0.12),
                    iconColor: AppTheme.electricBlue,
                    title: 'Location Updated',
                    subtitle: 'Your vehicle is at Mall • 2h ago',
                  ),
                  const SizedBox(height: 12),
                  _buildAlertTile(
                    icon: Icons.warning_rounded,
                    iconBg: AppTheme.amberWarning.withValues(alpha: 0.15),
                    iconColor: AppTheme.amberWarning,
                    title: 'Unusual Movement',
                    subtitle: 'Vehicle moved unexpectedly • 3h ago',
                  ),

                  // Backend alerts list if any
                  if (_alerts.isNotEmpty) ...[
                    const SizedBox(height: 18),
                    const Text('Audit Trail Alerts', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
                    const SizedBox(height: 8),
                    ..._alerts.take(4).map((a) => Container(
                          margin: const EdgeInsets.only(bottom: 10),
                          padding: const EdgeInsets.all(14),
                          decoration: BoxDecoration(
                            color: Colors.white,
                            borderRadius: BorderRadius.circular(16),
                            border: Border.all(color: AppTheme.borderLight),
                            boxShadow: AppTheme.cardShadow,
                          ),
                          child: Row(
                            children: [
                              const Icon(Icons.shield, color: AppTheme.electricBlue, size: 24),
                              const SizedBox(width: 12),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(a['title'] ?? 'Security Incident',
                                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                                    Text(a['description'] ?? '',
                                        style: const TextStyle(fontSize: 11, color: AppTheme.textMuted)),
                                  ],
                                ),
                              ),
                            ],
                          ),
                        )),
                  ],
                ],
              ),
            ),
    );
  }

  Widget _buildAlertTile({
    required IconData icon,
    required Color iconBg,
    required Color iconColor,
    required String title,
    required String subtitle,
  }) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: AppTheme.borderLight),
        boxShadow: AppTheme.cardShadow,
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(color: iconBg, shape: BoxShape.circle),
            child: Icon(icon, color: iconColor, size: 22),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title,
                    style: const TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w700,
                      color: AppTheme.darkNavy,
                    )),
                const SizedBox(height: 2),
                Text(subtitle, style: const TextStyle(fontSize: 12, color: AppTheme.textMuted)),
              ],
            ),
          ),
          const Icon(Icons.arrow_forward_ios_rounded, size: 12, color: AppTheme.textMuted),
        ],
      ),
    );
  }
}
