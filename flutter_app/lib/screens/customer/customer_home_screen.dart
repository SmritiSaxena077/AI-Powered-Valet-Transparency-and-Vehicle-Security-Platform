import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:qr_flutter/qr_flutter.dart';
import '../../core/app_theme.dart';
import '../../providers/auth_provider.dart';
import '../../services/api_service.dart';
import '../tracking/live_map_screen.dart';
import 'book_valet_screen.dart';
import 'ai_insights_screen.dart';
import 'security_alerts_screen.dart';
import 'my_vehicles_screen.dart';
import 'profile_screen.dart';

class CustomerHomeScreen extends StatefulWidget {
  const CustomerHomeScreen({super.key});

  @override
  State<CustomerHomeScreen> createState() => _CustomerHomeScreenState();
}

class _CustomerHomeScreenState extends State<CustomerHomeScreen>
    with TickerProviderStateMixin {
  int _navIndex = 0;
  bool _loading = true;
  List<dynamic> _tickets = [];
  List<dynamic> _vehicles = [];
  List<dynamic> _notifications = [];

  late AnimationController _pulseController;
  late AnimationController _fadeController;

  @override
  void initState() {
    super.initState();
    _pulseController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1800),
    )..repeat(reverse: true);

    _fadeController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 800),
    )..forward();

    _refresh();
  }

  @override
  void dispose() {
    _pulseController.dispose();
    _fadeController.dispose();
    super.dispose();
  }

  Future<void> _refresh() async {
    setState(() => _loading = true);
    try {
      final results = await Future.wait([
        ApiService.getTickets(),
        ApiService.getVehicles(),
        ApiService.getNotifications(),
      ]);
      if (mounted) {
        setState(() {
          _tickets = results[0];
          _vehicles = results[1];
          _notifications = results[2];
        });
      }
    } catch (_) {}
    if (mounted) setState(() => _loading = false);
  }

  void _showTicketQrDialog(Map<String, dynamic> ticket) {
    showDialog(
      context: context,
      builder: (ctx) => Dialog(
        backgroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
        child: Padding(
          padding: const EdgeInsets.all(22),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Text(
                    ticket['ticket_uuid'] ?? 'VALET TICKET',
                    style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16, color: AppTheme.darkNavy),
                  ),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                    decoration: BoxDecoration(
                      color: AppTheme.electricBlue.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Text(
                      ticket['status'].toString().toUpperCase(),
                      style: const TextStyle(color: AppTheme.electricBlue, fontWeight: FontWeight.bold, fontSize: 11),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 18),
              QrImageView(
                data: ticket['qr_code_token'] ?? ticket['ticket_uuid'] ?? 'TKT',
                version: QrVersions.auto,
                size: 190,
              ),
              const SizedBox(height: 14),
              Text(
                'Security PIN: ${ticket['pin_code'] ?? '--'}',
                style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 18, color: AppTheme.electricBlue),
              ),
              const SizedBox(height: 4),
              Text(
                'Fee: Rs.${ticket['fee'] ?? 0} • ${(ticket['payment_status'] ?? 'unpaid').toUpperCase()}',
                style: const TextStyle(fontSize: 13, color: AppTheme.textMuted),
              ),
              const SizedBox(height: 20),
              SizedBox(
                width: double.infinity,
                child: ElevatedButton(
                  style: ElevatedButton.styleFrom(backgroundColor: AppTheme.darkNavy),
                  onPressed: () => Navigator.pop(ctx),
                  child: const Text('Close'),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppTheme.bgCanvas,
      body: IndexedStack(
        index: _navIndex,
        children: [
          _buildHomeDashboard(),
          _buildLiveTrackingTab(),
          _buildTicketCenterTab(),
          const SecurityAlertsScreen(),
          const ProfileScreen(),
        ],
      ),
      bottomNavigationBar: _buildModernCurvedNavBar(),
    );
  }

  // ---------------------------------------------------------------------------
  // SCREEN 4: FLAGSHIP HOME DASHBOARD
  // ---------------------------------------------------------------------------
  Widget _buildHomeDashboard() {
    final user = context.watch<AuthProvider>().user;
    final userName = user?.fullName.isNotEmpty == true ? user!.fullName.split(' ').first : 'Smriti';

    return Container(
      decoration: const BoxDecoration(
        gradient: AppTheme.pageBackgroundGradient,
      ),
      child: SafeArea(
        child: RefreshIndicator(
          onRefresh: _refresh,
          child: SingleChildScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
            child: FadeTransition(
              opacity: _fadeController,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (_loading)
                    const Padding(
                      padding: EdgeInsets.only(bottom: 8),
                      child: LinearProgressIndicator(
                        backgroundColor: Colors.transparent,
                        color: AppTheme.electricBlue,
                        minHeight: 2,
                      ),
                    ),
                  // Top Greeting Header with Menu & Notifications
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Hello, $userName! 👋',
                            style: const TextStyle(
                              fontSize: 22,
                              fontWeight: FontWeight.w900,
                              color: AppTheme.darkNavy,
                              letterSpacing: -0.4,
                            ),
                          ),
                          const SizedBox(height: 2),
                          const Text(
                            'Your vehicle is safe & secure',
                            style: TextStyle(
                              fontSize: 13,
                              color: AppTheme.textMuted,
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                        ],
                      ),
                      Stack(
                        children: [
                          Container(
                            decoration: BoxDecoration(
                              color: Colors.white,
                              shape: BoxShape.circle,
                              boxShadow: AppTheme.cardShadow,
                              border: Border.all(color: AppTheme.borderLight),
                            ),
                            child: IconButton(
                              icon: const Icon(Icons.notifications_none_rounded, color: AppTheme.darkNavy),
                              onPressed: () {
                                Navigator.push(
                                  context,
                                  MaterialPageRoute(builder: (_) => const SecurityAlertsScreen()),
                                );
                              },
                            ),
                          ),
                          if (_notifications.isNotEmpty)
                            Positioned(
                              top: 10,
                              right: 12,
                              child: Container(
                                width: 9,
                                height: 9,
                                decoration: const BoxDecoration(
                                  color: AppTheme.alertCoral,
                                  shape: BoxShape.circle,
                                ),
                              ),
                            ),
                        ],
                      ),
                    ],
                  ),
                  const SizedBox(height: 18),

                  // Vehicle Status Badge Card with Pulsing Glow Animation
                  AnimatedBuilder(
                    animation: _pulseController,
                    builder: (ctx, child) {
                      return Container(
                        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
                        decoration: BoxDecoration(
                          color: Colors.white,
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(color: AppTheme.borderLight),
                          boxShadow: [
                            BoxShadow(
                              color: AppTheme.emeraldGreen.withValues(alpha: 0.08 + 0.06 * _pulseController.value),
                              blurRadius: 16,
                              offset: const Offset(0, 4),
                            ),
                          ],
                        ),
                        child: Row(
                          children: [
                            Container(
                              padding: const EdgeInsets.all(10),
                              decoration: BoxDecoration(
                                color: AppTheme.emeraldGreen.withValues(alpha: 0.15),
                                shape: BoxShape.circle,
                              ),
                              child: const Icon(Icons.check_circle_rounded, color: AppTheme.emeraldGreen, size: 24),
                            ),
                            const SizedBox(width: 14),
                            const Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    'Vehicle Status',
                                    style: TextStyle(fontSize: 11, color: AppTheme.textMuted, fontWeight: FontWeight.w500),
                                  ),
                                  Text(
                                    'Secure',
                                    style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: AppTheme.darkNavy),
                                  ),
                                  Text(
                                    'Last Updated: 2 min ago',
                                    style: TextStyle(fontSize: 11, color: AppTheme.textMuted),
                                  ),
                                ],
                              ),
                            ),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                              decoration: BoxDecoration(
                                color: AppTheme.emeraldGreen.withValues(alpha: 0.12),
                                borderRadius: BorderRadius.circular(12),
                              ),
                              child: const Row(
                                children: [
                                  Icon(Icons.shield_rounded, size: 14, color: AppTheme.emeraldGreen),
                                  SizedBox(width: 4),
                                  Text('Protected',
                                      style: TextStyle(
                                          color: AppTheme.emeraldGreen, fontWeight: FontWeight.bold, fontSize: 11)),
                                ],
                              ),
                            ),
                          ],
                        ),
                      );
                    },
                  ),
                  const SizedBox(height: 18),

                  // Centerpiece BMW Car Card
                  Container(
                    height: 175,
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(22),
                      boxShadow: AppTheme.elevatedShadow,
                      image: const DecorationImage(
                        image: AssetImage('assets/images/hero-valet-car.jpg'),
                        fit: BoxFit.cover,
                      ),
                    ),
                    clipBehavior: Clip.antiAlias,
                    child: Container(
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(22),
                        gradient: LinearGradient(
                          begin: Alignment.bottomCenter,
                          end: Alignment.topCenter,
                          colors: [
                            AppTheme.darkNavy.withValues(alpha: 0.75),
                            Colors.transparent,
                          ],
                        ),
                      ),
                      padding: const EdgeInsets.all(16),
                      alignment: Alignment.bottomLeft,
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Column(
                            mainAxisSize: MainAxisSize.min,
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                _vehicles.isNotEmpty
                                    ? '${_vehicles.first['make'] ?? 'BMW'} ${_vehicles.first['model'] ?? '3 Series'}'
                                    : 'BMW 3 Series (M340i)',
                                style: const TextStyle(
                                    color: Colors.white, fontWeight: FontWeight.w800, fontSize: 16),
                              ),
                              Text(
                                _vehicles.isNotEmpty
                                    ? 'Registration: ${_vehicles.first['plate_number'] ?? 'UP16AX1234'}'
                                    : 'Registration: UP16AX1234',
                                style: const TextStyle(color: Colors.white70, fontSize: 12),
                              ),
                            ],
                          ),
                          InkWell(
                            onTap: () {
                              Navigator.push(
                                context,
                                MaterialPageRoute(builder: (_) => const MyVehiclesScreen()),
                              );
                            },
                            child: Container(
                              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                              decoration: BoxDecoration(
                                color: Colors.white.withValues(alpha: 0.25),
                                borderRadius: BorderRadius.circular(12),
                              ),
                              child: const Row(
                                children: [
                                  Text('Details', style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 11)),
                                  Icon(Icons.chevron_right, color: Colors.white, size: 16),
                                ],
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 22),

                  // 4 Quick Action Rounded Square Tiles
                  Row(
                    children: [
                      _actionTile(
                        icon: Icons.car_rental_rounded,
                        label: 'Book Valet',
                        color: AppTheme.electricBlue,
                        onTap: () async {
                          final res = await Navigator.push(
                            context,
                            MaterialPageRoute(builder: (_) => const BookValetScreen()),
                          );
                          if (res == true) _refresh();
                        },
                      ),
                      const SizedBox(width: 12),
                      _actionTile(
                        icon: Icons.radar_rounded,
                        label: 'Track Vehicle',
                        color: const Color(0xFF6366F1),
                        onTap: () {
                          if (_tickets.isNotEmpty) {
                            final t = _tickets.first;
                            Navigator.push(
                              context,
                              MaterialPageRoute(
                                builder: (_) => LiveMapScreen(
                                  ticketId: t['id'],
                                  ticketUuid: t['ticket_uuid'] ?? '',
                                  vehiclePlate: 'UP16AX1234',
                                ),
                              ),
                            );
                          } else {
                            setState(() => _navIndex = 1);
                          }
                        },
                      ),
                      const SizedBox(width: 12),
                      _actionTile(
                        icon: Icons.shield_outlined,
                        label: 'Security Alerts',
                        color: AppTheme.alertCoral,
                        onTap: () {
                          Navigator.push(
                            context,
                            MaterialPageRoute(builder: (_) => const SecurityAlertsScreen()),
                          );
                        },
                      ),
                      const SizedBox(width: 12),
                      _actionTile(
                        icon: Icons.auto_awesome,
                        label: 'Analytics',
                        color: const Color(0xFF0284C7),
                        onTap: () {
                          Navigator.push(
                            context,
                            MaterialPageRoute(builder: (_) => const AiInsightsScreen()),
                          );
                        },
                      ),
                    ],
                  ),
                  const SizedBox(height: 24),

                  // Quick Stats Row
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text(
                        'Quick Stats',
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                          color: AppTheme.darkNavy,
                        ),
                      ),
                      InkWell(
                        onTap: () {
                          Navigator.push(
                            context,
                            MaterialPageRoute(builder: (_) => const AiInsightsScreen()),
                          );
                        },
                        child: const Text(
                          'View All ->',
                          style: TextStyle(color: AppTheme.textMuted, fontSize: 13, fontWeight: FontWeight.w600),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: _statCard(
                          icon: Icons.check_circle_outline_rounded,
                          iconColor: AppTheme.emeraldGreen,
                          value: '98%',
                          label: 'Security Score',
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: _statCard(
                          icon: Icons.calendar_month_outlined,
                          iconColor: AppTheme.electricBlue,
                          value: '${_tickets.length > 5 ? _tickets.length : 12}',
                          label: 'Valet Activities',
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 24),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  // ---------------------------------------------------------------------------
  // SCREEN 5: LIVE TRACKING EMBED TAB
  // ---------------------------------------------------------------------------
  Widget _buildLiveTrackingTab() {
    if (_tickets.isEmpty) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.radar_rounded, size: 64, color: AppTheme.electricBlue),
            const SizedBox(height: 12),
            const Text('No Active Valet Tickets', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
            const SizedBox(height: 4),
            const Text('Book a valet to start tracking in real-time.', style: TextStyle(color: AppTheme.textMuted)),
            const SizedBox(height: 16),
            ElevatedButton(
              style: ElevatedButton.styleFrom(backgroundColor: AppTheme.darkNavy),
              onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const BookValetScreen())),
              child: const Text('Book Valet'),
            ),
          ],
        ),
      );
    }

    final t = _tickets.first;
    return LiveMapScreen(
      ticketId: t['id'],
      ticketUuid: t['ticket_uuid'] ?? '',
      vehiclePlate: 'UP16AX1234',
    );
  }

  // ---------------------------------------------------------------------------
  // SCREEN: TICKET & QR VAULT TAB
  // ---------------------------------------------------------------------------
  Widget _buildTicketCenterTab() {
    return Scaffold(
      backgroundColor: AppTheme.bgCanvas,
      appBar: AppBar(
        title: const Text('Valet Tickets & QR Pass', style: TextStyle(fontWeight: FontWeight.w800, color: AppTheme.darkNavy)),
      ),
      body: _tickets.isEmpty
          ? const Center(child: Text('No tickets found.'))
          : ListView.builder(
              padding: const EdgeInsets.all(16),
              itemCount: _tickets.length,
              itemBuilder: (ctx, i) {
                final t = _tickets[i];
                return Card(
                  margin: const EdgeInsets.only(bottom: 14),
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text(t['ticket_uuid'] ?? '', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16)),
                            Chip(label: Text(t['status'].toString().toUpperCase())),
                          ],
                        ),
                        Text('PIN: ${t['pin_code']} • Fee: Rs.${t['fee']} • ${(t['payment_status'] ?? 'unpaid').toUpperCase()}'),
                        const SizedBox(height: 14),
                        Row(
                          children: [
                            ElevatedButton.icon(
                              style: ElevatedButton.styleFrom(backgroundColor: AppTheme.darkNavy),
                              onPressed: () => _showTicketQrDialog(t),
                              icon: const Icon(Icons.qr_code, size: 16),
                              label: const Text('View QR Pass'),
                            ),
                            const SizedBox(width: 8),
                            OutlinedButton.icon(
                              onPressed: () {
                                Navigator.push(
                                  context,
                                  MaterialPageRoute(
                                    builder: (_) => LiveMapScreen(
                                      ticketId: t['id'],
                                      ticketUuid: t['ticket_uuid'],
                                    ),
                                  ),
                                );
                              },
                              icon: const Icon(Icons.near_me, size: 16),
                              label: const Text('Live Track'),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                );
              },
            ),
    );
  }

  // ---------------------------------------------------------------------------
  // MODERN CURVED BOTTOM NAVIGATION BAR
  // ---------------------------------------------------------------------------
  Widget _buildModernCurvedNavBar() {
    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: const BorderRadius.only(
          topLeft: Radius.circular(24),
          topRight: Radius.circular(24),
        ),
        boxShadow: [
          BoxShadow(
            color: const Color(0xFF0F172A).withValues(alpha: 0.08),
            blurRadius: 20,
            offset: const Offset(0, -4),
          ),
        ],
      ),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceAround,
            children: [
              _navBarItem(Icons.home_filled, 'Home', 0),
              _navBarItem(Icons.near_me_rounded, 'Track', 1),
              // Floating Center Action Button
              GestureDetector(
                onTap: () {
                  if (_tickets.isNotEmpty) {
                    _showTicketQrDialog(_tickets.first);
                  } else {
                    Navigator.push(context, MaterialPageRoute(builder: (_) => const BookValetScreen()));
                  }
                },
                child: Container(
                  height: 52,
                  width: 52,
                  decoration: BoxDecoration(
                    color: AppTheme.darkNavy,
                    shape: BoxShape.circle,
                    boxShadow: [
                      BoxShadow(
                        color: AppTheme.darkNavy.withValues(alpha: 0.35),
                        blurRadius: 12,
                        offset: const Offset(0, 4),
                      ),
                    ],
                  ),
                  child: const Icon(Icons.directions_car_filled, color: Colors.white, size: 26),
                ),
              ),
              _navBarItem(Icons.shield_outlined, 'Security', 3),
              _navBarItem(Icons.person_outline_rounded, 'Profile', 4),
            ],
          ),
        ),
      ),
    );
  }

  Widget _navBarItem(IconData icon, String label, int index) {
    final active = _navIndex == index;
    return InkWell(
      onTap: () => setState(() => _navIndex = index),
      borderRadius: BorderRadius.circular(16),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              icon,
              size: 22,
              color: active ? AppTheme.electricBlue : AppTheme.textMuted,
            ),
            const SizedBox(height: 4),
            Text(
              label,
              style: TextStyle(
                fontSize: 10,
                fontWeight: active ? FontWeight.w800 : FontWeight.w500,
                color: active ? AppTheme.electricBlue : AppTheme.textMuted,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _actionTile({
    required IconData icon,
    required String label,
    required Color color,
    required VoidCallback onTap,
  }) {
    return Expanded(
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(18),
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 8),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(18),
            border: Border.all(color: AppTheme.borderLight),
            boxShadow: AppTheme.cardShadow,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: color.withValues(alpha: 0.12),
                  shape: BoxShape.circle,
                ),
                child: Icon(icon, color: color, size: 22),
              ),
              const SizedBox(height: 8),
              Text(
                label,
                textAlign: TextAlign.center,
                style: const TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                  color: AppTheme.darkNavy,
                  height: 1.2,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _statCard({
    required IconData icon,
    required Color iconColor,
    required String value,
    required String label,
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
            decoration: BoxDecoration(
              color: iconColor.withValues(alpha: 0.12),
              shape: BoxShape.circle,
            ),
            child: Icon(icon, color: iconColor, size: 22),
          ),
          const SizedBox(width: 12),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                value,
                style: const TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w800,
                  color: AppTheme.darkNavy,
                ),
              ),
              Text(
                label,
                style: const TextStyle(fontSize: 11, color: AppTheme.textMuted),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
