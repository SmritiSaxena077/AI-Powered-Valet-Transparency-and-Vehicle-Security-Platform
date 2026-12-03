import 'dart:async';
import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';
import '../../core/app_theme.dart';
import '../../providers/auth_provider.dart';
import '../../services/api_service.dart';
import '../tracking/live_map_screen.dart';
import '../tracking/vehicle_gps_tracker_screen.dart';
import '../../widgets/settings_sheet.dart';
import 'ticket_detail_sheet.dart';
import 'vehicle_registration_screen.dart';

class StaffHomeScreen extends StatefulWidget {
  const StaffHomeScreen({super.key});

  @override
  State<StaffHomeScreen> createState() => _StaffHomeScreenState();
}

class _StaffHomeScreenState extends State<StaffHomeScreen> {
  int _tab = 0;
  bool _loading = true;
  Timer? _pollTimer;

  List<dynamic> _tickets = [];
  List<dynamic> _history = [];
  List<dynamic> _queue = [];
  List<dynamic> _slots = [];
  List<dynamic> _zones = [];
  List<dynamic> _devices = [];
  List<dynamic> _notifications = [];
  int _unreadCount = 0;
  int _lastKnownQueueCount = 0;

  Map<String, dynamic> _parkingStats = {};
  final _searchCtrl = TextEditingController();
  final _historySearchCtrl = TextEditingController();
  String _statusFilter = 'all';
  String _slotZoneFilter = 'ALL';

  @override
  void initState() {
    super.initState();
    _refresh();
    // Auto-poll every 12s for live incoming customer REQUEST MY CAR alerts
    _pollTimer = Timer.periodic(const Duration(seconds: 12), (_) => _quietPollNotifications());
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _searchCtrl.dispose();
    _historySearchCtrl.dispose();
    super.dispose();
  }

  Future<void> _quietPollNotifications() async {
    try {
      final results = await Future.wait([
        ApiService.getRetrievalQueue(),
        ApiService.getNotificationsData(),
      ]);
      if (!mounted) return;
      final newQueue = results[0] as List<dynamic>;
      final notifData = results[1] as Map<String, dynamic>;
      final unread = (notifData['unread_count'] ?? 0) as int;
      final notifs = (notifData['notifications'] as List<dynamic>?) ?? [];

      if (newQueue.length > _lastKnownQueueCount && _lastKnownQueueCount > 0) {
        _snack('New customer pickup request received!');
      }
      setState(() {
        _queue = newQueue;
        _lastKnownQueueCount = newQueue.length;
        _unreadCount = unread;
        _notifications = notifs;
      });
    } catch (_) {}
  }

  Future<void> _refresh() async {
    setState(() => _loading = true);
    try {
      final results = await Future.wait([
        ApiService.getTickets(activeOnly: true, search: _searchCtrl.text),
        ApiService.getRetrievalQueue(),
        ApiService.getParkingSlots(),
        ApiService.getParkingZones(),
        ApiService.getParkingStats(),
        ApiService.getGpsDevices(),
        ApiService.getTicketHistory(search: _historySearchCtrl.text),
        ApiService.getNotificationsData(),
      ]);
      if (!mounted) return;
      final notifData = results[7] as Map<String, dynamic>;
      final q = results[1] as List<dynamic>;
      setState(() {
        _tickets = results[0] as List<dynamic>;
        _queue = q;
        _lastKnownQueueCount = q.length;
        _slots = results[2] as List<dynamic>;
        _zones = results[3] as List<dynamic>;
        _parkingStats = results[4] as Map<String, dynamic>;
        _devices = results[5] as List<dynamic>;
        _history = results[6] as List<dynamic>;
        _unreadCount = (notifData['unread_count'] ?? 0) as int;
        _notifications = (notifData['notifications'] as List<dynamic>?) ?? [];
      });
    } catch (e) {
      _snack(e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _snack(String msg, {bool isError = false}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(msg),
        backgroundColor: isError ? AppTheme.alertCoral : AppTheme.electricBlue,
      ),
    );
  }

  Future<void> _openRegisterVehicle() async {
    final created = await Navigator.push<bool>(
      context,
      MaterialPageRoute(builder: (_) => const VehicleRegistrationScreen()),
    );
    if (created == true) {
      _refresh();
    }
  }

  Future<void> _advanceRetrieval(int requestId, String newStatus) async {
    try {
      await ApiService.updateRetrievalStatus(requestId, newStatus);
      _snack('Vehicle status updated to ${AppTheme.statusLabel(newStatus)}');
      _refresh();
    } catch (e) {
      _snack(e.toString(), isError: true);
    }
  }

  void _openNotificationsSheet() {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppTheme.surfaceCard,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
      ),
      builder: (ctx) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text(
                  'Staff Alerts & Pickup Notifications',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800),
                ),
                IconButton(
                  icon: const Icon(Icons.close),
                  onPressed: () => Navigator.pop(ctx),
                ),
              ],
            ),
            const SizedBox(height: 8),
            if (_notifications.isEmpty)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 24),
                child: Center(
                  child: Text('No pending alerts.', style: TextStyle(color: AppTheme.textMuted)),
                ),
              )
            else
              Flexible(
                child: ListView.separated(
                  shrinkWrap: true,
                  itemCount: _notifications.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 8),
                  itemBuilder: (_, i) {
                    final n = _notifications[i] as Map<String, dynamic>;
                    final isPickup = n['type'] == 'pickup';
                    return ListTile(
                      tileColor: AppTheme.darkNavy,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(14),
                        side: const BorderSide(color: AppTheme.borderNavy),
                      ),
                      leading: Icon(
                        isPickup ? Icons.directions_car_filled : Icons.shield_outlined,
                        color: isPickup ? AppTheme.amberWarning : AppTheme.skyBlue,
                      ),
                      title: Text(
                        (n['title'] ?? '').toString(),
                        style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13.5),
                      ),
                      subtitle: Text(
                        (n['message'] ?? '').toString(),
                        style: const TextStyle(fontSize: 12, color: AppTheme.textMuted),
                      ),
                      onTap: () {
                        Navigator.pop(ctx);
                        if (isPickup) setState(() => _tab = 1);
                      },
                    );
                  },
                ),
              ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final user = context.watch<AuthProvider>().user;

    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Valet Staff Console', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
            Text(
              user?.fullName ?? 'Valet Attendant',
              style: const TextStyle(fontSize: 11.5, color: AppTheme.skyBlue, fontWeight: FontWeight.w500),
            ),
          ],
        ),
        actions: [
          Stack(
            children: [
              IconButton(
                tooltip: 'Notifications',
                onPressed: _openNotificationsSheet,
                icon: const Icon(Icons.notifications_outlined),
              ),
              if (_unreadCount > 0)
                Positioned(
                  top: 8,
                  right: 8,
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
                    decoration: BoxDecoration(
                      color: AppTheme.alertCoral,
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Text(
                      '$_unreadCount',
                      style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: Colors.white),
                    ),
                  ),
                ),
            ],
          ),
          IconButton(tooltip: 'Refresh', onPressed: _refresh, icon: const Icon(Icons.refresh)),
          IconButton(
            tooltip: 'Settings & Theme',
            onPressed: () => showAppSettingsSheet(context),
            icon: const Icon(Icons.settings_outlined),
          ),
          IconButton(
            tooltip: 'Logout',
            onPressed: () => context.read<AuthProvider>().logout(),
            icon: const Icon(Icons.logout_rounded),
          ),
        ],
      ),
      floatingActionButton: _tab == 0
          ? FloatingActionButton.extended(
              backgroundColor: AppTheme.electricBlue,
              foregroundColor: Colors.white,
              onPressed: _openRegisterVehicle,
              icon: const Icon(Icons.add_a_photo_rounded),
              label: const Text('Register Vehicle', style: TextStyle(fontWeight: FontWeight.w700)),
            )
          : null,
      body: _loading
          ? const Center(child: CircularProgressIndicator(color: AppTheme.skyBlue))
          : IndexedStack(
              index: _tab,
              children: [
                _buildParkedTab(),
                _buildPickupsTab(),
                _buildSlotsTab(),
                _buildHistoryTab(),
                _buildGpsDevicesTab(),
              ],
            ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: [
          const NavigationDestination(
            icon: Icon(Icons.directions_car_outlined),
            selectedIcon: Icon(Icons.directions_car_filled),
            label: 'Parked',
          ),
          NavigationDestination(
            icon: Badge(
              isLabelVisible: _queue.isNotEmpty,
              label: Text('${_queue.length}'),
              child: const Icon(Icons.notifications_active_outlined),
            ),
            label: 'Pickups',
          ),
          const NavigationDestination(icon: Icon(Icons.grid_view_rounded), label: 'Slots'),
          const NavigationDestination(icon: Icon(Icons.history_rounded), label: 'History'),
          const NavigationDestination(icon: Icon(Icons.gps_fixed_rounded), label: 'GPS'),
        ],
      ),
    );
  }

  Widget _buildParkedTab() {
    final searchQuery = _searchCtrl.text.trim().toLowerCase();
    final filtered = _tickets.where((t) {
      final status = (t['status'] ?? '').toString();
      if (_statusFilter != 'all' && status != _statusFilter) return false;
      if (searchQuery.isEmpty) return true;
      final v = (t['vehicle'] as Map<String, dynamic>?) ?? {};
      final plate = (v['license_plate'] ?? '').toString().toLowerCase();
      final uuid = (t['ticket_uuid'] ?? '').toString().toLowerCase();
      final cust = (t['customer_name'] ?? '').toString().toLowerCase();
      final phone = (t['customer_phone'] ?? '').toString().toLowerCase();
      return plate.contains(searchQuery) ||
          uuid.contains(searchQuery) ||
          cust.contains(searchQuery) ||
          phone.contains(searchQuery);
    }).toList();

    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 90),
        children: [
          // Quick Register CTA Banner
          InkWell(
            onTap: _openRegisterVehicle,
            borderRadius: BorderRadius.circular(18),
            child: Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                gradient: AppTheme.heroCardGradient,
                borderRadius: BorderRadius.circular(18),
                border: Border.all(color: AppTheme.electricBlue.withValues(alpha: 0.45)),
              ),
              child: Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: AppTheme.electricBlue,
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: const Icon(Icons.add_a_photo_rounded, color: Colors.white),
                  ),
                  const SizedBox(width: 14),
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Register New Vehicle',
                          style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800),
                        ),
                        SizedBox(height: 2),
                        Text(
                          'Camera inspection • Slot assign • Send SMS/WhatsApp ticket',
                          style: TextStyle(fontSize: 11.5, color: AppTheme.textSecondary),
                        ),
                      ],
                    ),
                  ),
                  const Icon(Icons.arrow_forward_ios_rounded, size: 16, color: AppTheme.skyBlue),
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),

          // Live Search Field
          TextField(
            controller: _searchCtrl,
            onChanged: (_) => setState(() {}),
            decoration: InputDecoration(
              hintText: 'Search by Reg No, Ticket ID, Customer...',
              prefixIcon: const Icon(Icons.search_rounded),
              suffixIcon: _searchCtrl.text.isNotEmpty
                  ? IconButton(
                      icon: const Icon(Icons.clear),
                      onPressed: () {
                        _searchCtrl.clear();
                        setState(() {});
                      },
                    )
                  : null,
            ),
          ),
          const SizedBox(height: 10),

          // Filter Chips
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                _filterChip('all', 'All Active (${_tickets.length})'),
                _filterChip('parked', 'Parked'),
                _filterChip('retrieval_requested', 'Pickup Req.'),
                _filterChip('in_retrieval', 'Preparing'),
                _filterChip('ready_for_pickup', 'Ready'),
              ],
            ),
          ),
          const SizedBox(height: 12),

          if (filtered.isEmpty)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  children: [
                    Icon(Icons.directions_car_outlined, size: 40, color: AppTheme.mutedCol(context)),
                    const SizedBox(height: 8),
                    const Text(
                      'No vehicles registered yet',
                      style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      'Tap Register Vehicle above to check in a car.',
                      style: TextStyle(fontSize: 12, color: AppTheme.mutedCol(context)),
                    ),
                  ],
                ),
              ),
            )
          else
            ...filtered.map((raw) {
              final t = raw as Map<String, dynamic>;
              final v = (t['vehicle'] as Map<String, dynamic>?) ?? {};
              final s = (t['parking_slot'] as Map<String, dynamic>?) ?? {};
              final images = (t['images'] as List<dynamic>?) ?? [];
              final status = (t['status'] ?? '').toString();
              final statusColor = AppTheme.statusColor(status);
              final plate = (v['license_plate'] ?? '—').toString();

              return Card(
                margin: const EdgeInsets.only(bottom: 12),
                child: InkWell(
                  borderRadius: BorderRadius.circular(18),
                  onTap: () => showTicketDetailSheet(context, t, onUpdated: _refresh),
                  child: Padding(
                    padding: const EdgeInsets.all(15),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Expanded(
                              child: Row(
                                children: [
                                  Flexible(
                                    child: Text(
                                      plate,
                                      overflow: TextOverflow.ellipsis,
                                      style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w900),
                                    ),
                                  ),
                                  const SizedBox(width: 8),
                                  Text(
                                    (t['ticket_uuid'] ?? '').toString(),
                                    style: const TextStyle(fontSize: 11, color: AppTheme.skyBlue, fontWeight: FontWeight.w600),
                                  ),
                                ],
                              ),
                            ),
                            const SizedBox(width: 8),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                              decoration: BoxDecoration(
                                color: statusColor.withValues(alpha: 0.16),
                                borderRadius: BorderRadius.circular(8),
                                border: Border.all(color: statusColor.withValues(alpha: 0.4)),
                              ),
                              child: Text(
                                AppTheme.statusLabel(status),
                                style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: statusColor),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Text(
                          '${v['make'] ?? ''} ${v['model'] ?? ''} (${v['color'] ?? ''}) • ${t['customer_name'] ?? 'Guest'}',
                          style: const TextStyle(fontSize: 13, color: AppTheme.textSecondary),
                        ),
                        const SizedBox(height: 6),
                        Row(
                          children: [
                            const Icon(Icons.local_parking_rounded, size: 15, color: AppTheme.skyBlue),
                            const SizedBox(width: 4),
                            Text(
                              s.isNotEmpty
                                  ? 'Zone ${s['section']} • ${s['floor_level']} • Slot ${s['slot_number']}'
                                  : 'Slot Pending',
                              style: const TextStyle(fontSize: 12, color: AppTheme.textMuted),
                            ),
                            const Spacer(),
                            const Icon(Icons.photo_camera_outlined, size: 14, color: AppTheme.textMuted),
                            const SizedBox(width: 4),
                            Text('${images.length} photos', style: const TextStyle(fontSize: 11.5, color: AppTheme.textMuted)),
                          ],
                        ),
                        const SizedBox(height: 12),
                        Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: [
                            OutlinedButton.icon(
                              icon: const Icon(Icons.qr_code_2_rounded, size: 16),
                              label: const Text('Ticket & Send'),
                              onPressed: () => showTicketDetailSheet(context, t, onUpdated: _refresh),
                            ),
                            OutlinedButton.icon(
                              icon: const Icon(Icons.map_outlined, size: 16),
                              label: const Text('Live Map'),
                              onPressed: () {
                                Navigator.push(
                                  context,
                                  MaterialPageRoute(
                                    builder: (_) => LiveMapScreen(
                                      ticketId: t['id'],
                                      ticketUuid: (t['ticket_uuid'] ?? '').toString(),
                                      vehiclePlate: plate,
                                    ),
                                  ),
                                );
                              },
                            ),
                            if (status != 'completed')
                              ElevatedButton.icon(
                                style: ElevatedButton.styleFrom(backgroundColor: AppTheme.emeraldGreen),
                                icon: const Icon(Icons.verified_outlined, size: 16),
                                label: const Text('Verify Customer OTP'),
                                onPressed: () async {
                                  final ok = await showHandoverVerificationDialog(
                                    context,
                                    ticketId: t['id'],
                                    plate: plate,
                                    customerName: (t['customer_name'] ?? 'Customer').toString(),
                                    ticketUuid: (t['ticket_uuid'] ?? '').toString(),
                                    slotNumber: s['slot_number']?.toString(),
                                  );
                                  if (ok) {
                                    _snack('Vehicle handed over and slot released!');
                                    _refresh();
                                  }
                                },
                              ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ),
              );
            }),
        ],
      ),
    );
  }

  Widget _filterChip(String value, String label) {
    return Padding(
      padding: const EdgeInsets.only(right: 8),
      child: ChoiceChip(
        label: Text(label, style: const TextStyle(fontSize: 11.5)),
        selected: _statusFilter == value,
        onSelected: (_) => setState(() => _statusFilter = value),
      ),
    );
  }

  Widget _buildPickupsTab() {
    return RefreshIndicator(
      onRefresh: _refresh,
      child: _queue.isEmpty
          ? ListView(
              children: const [
                SizedBox(height: 120),
                Icon(Icons.check_circle_outline, size: 54, color: AppTheme.emeraldGreen),
                SizedBox(height: 12),
                Center(
                  child: Text(
                    'No pending vehicle pickup requests.',
                    style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
                  ),
                ),
                SizedBox(height: 4),
                Center(
                  child: Text(
                    'Requests from customer web tickets appear here automatically.',
                    style: TextStyle(fontSize: 12, color: AppTheme.textMuted),
                  ),
                ),
              ],
            )
          : ListView.builder(
              padding: const EdgeInsets.all(16),
              itemCount: _queue.length,
              itemBuilder: (ctx, i) {
                final q = _queue[i] as Map<String, dynamic>;
                final status = (q['status'] ?? 'queued').toString();
                final plate = (q['license_plate'] ?? 'Ticket #${q['ticket_id']}').toString();
                final slotNum = (q['slot_number'] ?? 'Unassigned').toString();
                final zoneCode = (q['zone_code'] ?? '—').toString();
                final floor = (q['floor_level'] ?? '—').toString();
                final custName = (q['customer_name'] ?? 'Customer').toString();
                final reqTimeRaw = (q['requested_at'] ?? '').toString();
                String reqTimeFormatted = 'Just now';
                if (reqTimeRaw.isNotEmpty) {
                  try {
                    reqTimeFormatted = DateFormat('dd MMM, hh:mm a').format(DateTime.parse(reqTimeRaw).toLocal());
                  } catch (_) {
                    reqTimeFormatted = reqTimeRaw;
                  }
                }
                final color = AppTheme.statusColor(status);

                return Card(
                  margin: const EdgeInsets.only(bottom: 12),
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text(
                              plate,
                              style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900),
                            ),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                              decoration: BoxDecoration(
                                color: color.withValues(alpha: 0.16),
                                borderRadius: BorderRadius.circular(10),
                              ),
                              child: Text(
                                AppTheme.statusLabel(status),
                                style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: color),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Text(
                          '${q['vehicle_brand_model'] ?? ''} (${q['vehicle_color'] ?? ''}) • $custName',
                          style: const TextStyle(fontSize: 13, color: AppTheme.textSecondary),
                        ),
                        const SizedBox(height: 6),
                        Row(
                          children: [
                            const Icon(Icons.location_on_outlined, size: 15, color: AppTheme.skyBlue),
                            const SizedBox(width: 4),
                            Expanded(
                              child: Text(
                                'Zone $zoneCode • Slot $slotNum ($floor) • Ticket ${q['ticket_uuid'] ?? ''}',
                                style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 4),
                        Row(
                          children: [
                            const Icon(Icons.schedule_rounded, size: 14, color: AppTheme.amberWarning),
                            const SizedBox(width: 4),
                            Text(
                              'Requested: $reqTimeFormatted • ETA ~${q['estimated_retrieval_mins']} min',
                              style: const TextStyle(fontSize: 12, color: AppTheme.textMuted),
                            ),
                          ],
                        ),
                        const SizedBox(height: 14),
                        Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: [
                            if (status == 'queued')
                              ElevatedButton.icon(
                                icon: const Icon(Icons.search_rounded, size: 17),
                                label: const Text('Locating Vehicle'),
                                onPressed: () => _advanceRetrieval(q['id'], 'locating'),
                              ),
                            if (status == 'queued' || status == 'locating' || status == 'assigned')
                              ElevatedButton.icon(
                                icon: const Icon(Icons.directions_run_rounded, size: 17),
                                label: const Text('Being Retrieved'),
                                onPressed: () => _advanceRetrieval(q['id'], 'preparing'),
                              ),
                            if (status == 'preparing' || status == 'locating')
                              ElevatedButton.icon(
                                style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF0369A1)),
                                icon: const Icon(Icons.commute_rounded, size: 17),
                                label: const Text('On Way To Exit'),
                                onPressed: () => _advanceRetrieval(q['id'], 'on_the_way'),
                              ),
                            if (status == 'preparing' || status == 'assigned' || status == 'fetching' || status == 'on_the_way')
                              ElevatedButton.icon(
                                style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF0284C7)),
                                icon: const Icon(Icons.car_rental_rounded, size: 17),
                                label: const Text('Ready At Exit'),
                                onPressed: () => _advanceRetrieval(q['id'], 'ready'),
                              ),
                            ElevatedButton.icon(
                              style: ElevatedButton.styleFrom(backgroundColor: AppTheme.emeraldGreen),
                              icon: const Icon(Icons.verified_user_rounded, size: 17),
                              label: const Text('Verify Customer OTP'),
                              onPressed: () async {
                                final ok = await showHandoverVerificationDialog(
                                  context,
                                  ticketId: q['ticket_id'],
                                  plate: plate,
                                  customerName: custName,
                                  ticketUuid: (q['ticket_uuid'] ?? '').toString(),
                                  slotNumber: slotNum,
                                );
                                if (ok) {
                                  _snack('OTP verified & Slot $slotNum released!');
                                  _refresh();
                                }
                              },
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

  Widget _buildSlotsTab() {
    final filteredSlots = _slotZoneFilter == 'ALL'
        ? _slots
        : _slots.where((s) => s['section'] == _slotZoneFilter).toList();

    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceAround,
                children: [
                  _miniStat('Total', '${_parkingStats['total_slots'] ?? _slots.length}', AppTheme.skyBlue),
                  _miniStat('Available', '${_parkingStats['available_slots'] ?? 0}', AppTheme.emeraldGreen),
                  _miniStat('Occupied', '${_parkingStats['occupied_slots'] ?? 0}', AppTheme.alertCoral),
                  _miniStat('Rate', '${_parkingStats['occupancy_rate_pct'] ?? 0}%', AppTheme.amberWarning),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: const Text('All Zones'),
                    selected: _slotZoneFilter == 'ALL',
                    onSelected: (_) => setState(() => _slotZoneFilter = 'ALL'),
                  ),
                ),
                ..._zones.map((z) {
                  final code = (z['code'] ?? '').toString();
                  return Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text('Zone $code'),
                      selected: _slotZoneFilter == code,
                      onSelected: (_) => setState(() => _slotZoneFilter = code),
                    ),
                  );
                }),
              ],
            ),
          ),
          const SizedBox(height: 12),
          GridView.builder(
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
              crossAxisCount: 3,
              childAspectRatio: 1.25,
              crossAxisSpacing: 8,
              mainAxisSpacing: 8,
            ),
            itemCount: filteredSlots.length,
            itemBuilder: (ctx, i) {
              final s = filteredSlots[i] as Map<String, dynamic>;
              final st = (s['status'] ?? 'available').toString();
              final c = AppTheme.statusColor(st);
              return InkWell(
                borderRadius: BorderRadius.circular(14),
                onTap: st == 'occupied'
                    ? () => _snack('Slot ${s['slot_number']} is currently occupied.')
                    : () async {
                        try {
                          await ApiService.toggleSlotStatus(s['id']);
                          _refresh();
                        } catch (e) {
                          _snack(e.toString(), isError: true);
                        }
                      },
                child: Container(
                  padding: const EdgeInsets.all(8),
                  decoration: BoxDecoration(
                    color: c.withValues(alpha: 0.14),
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: c.withValues(alpha: 0.6)),
                  ),
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Text(
                        (s['slot_number'] ?? '').toString(),
                        style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13.5),
                      ),
                      Text(
                        (s['floor_level'] ?? '').toString(),
                        style: const TextStyle(fontSize: 9.5, color: AppTheme.textMuted),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        st.toUpperCase(),
                        style: TextStyle(fontSize: 9.5, fontWeight: FontWeight.w800, color: c),
                      ),
                    ],
                  ),
                ),
              );
            },
          ),
        ],
      ),
    );
  }

  Widget _miniStat(String label, String value, Color color) {
    return Column(
      children: [
        Text(value, style: TextStyle(fontSize: 19, fontWeight: FontWeight.w900, color: color)),
        Text(label, style: const TextStyle(fontSize: 11, color: AppTheme.textMuted)),
      ],
    );
  }

  Widget _buildHistoryTab() {
    final q = _historySearchCtrl.text.trim().toLowerCase();
    final items = _history.where((raw) {
      if (q.isEmpty) return true;
      final t = raw as Map<String, dynamic>;
      final v = (t['vehicle'] as Map<String, dynamic>?) ?? {};
      return (v['license_plate'] ?? '').toString().toLowerCase().contains(q) ||
          (t['ticket_uuid'] ?? '').toString().toLowerCase().contains(q) ||
          (t['customer_name'] ?? '').toString().toLowerCase().contains(q);
    }).toList();

    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          TextField(
            controller: _historySearchCtrl,
            onChanged: (_) => setState(() {}),
            decoration: const InputDecoration(
              hintText: 'Search parking & handover history...',
              prefixIcon: Icon(Icons.search_rounded),
            ),
          ),
          const SizedBox(height: 12),
          ...items.map((raw) {
            final t = raw as Map<String, dynamic>;
            final v = (t['vehicle'] as Map<String, dynamic>?) ?? {};
            final h = t['handover_record'] as Map<String, dynamic>?;
            final status = (t['status'] ?? '').toString();
            final statusColor = AppTheme.statusColor(status);

            return Card(
              margin: const EdgeInsets.only(bottom: 10),
              child: ListTile(
                onTap: () => showTicketDetailSheet(context, t, onUpdated: _refresh),
                leading: CircleAvatar(
                  backgroundColor: statusColor.withValues(alpha: 0.16),
                  child: Icon(
                    status == 'completed' ? Icons.check_rounded : Icons.local_parking_rounded,
                    color: statusColor,
                  ),
                ),
                title: Text(
                  '${v['license_plate'] ?? ''} • ${v['make'] ?? ''} ${v['model'] ?? ''}',
                  style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
                ),
                subtitle: Text(
                  '${t['ticket_uuid']} • ${t['customer_name'] ?? 'Guest'}'
                  '${h != null ? '\nReleased Slot ${h['released_slot_number'] ?? '-'} • ${h['total_duration_minutes']} min stay' : ''}',
                  style: const TextStyle(fontSize: 12, color: AppTheme.textMuted),
                ),
                trailing: Text(
                  AppTheme.statusLabel(status),
                  style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: statusColor),
                ),
              ),
            );
          }),
        ],
      ),
    );
  }

  Widget _buildGpsDevicesTab() {
    final activeTickets = _tickets.where((t) => t['status'] != 'completed').toList();
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        ElevatedButton.icon(
          onPressed: () {
            Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const VehicleGpsTrackerScreen()),
            );
          },
          icon: const Icon(Icons.satellite_alt_rounded),
          label: const Text('Launch In-Vehicle GPS Beacon Mode'),
        ),
        const SizedBox(height: 14),
        ..._devices.map((raw) {
          final d = raw as Map<String, dynamic>;
          final isAssigned = d['status'] == 'assigned';
          final assignedTicketId = d['assigned_ticket_id'];
          return Card(
            margin: const EdgeInsets.only(bottom: 10),
            child: ListTile(
              leading: Icon(
                Icons.phone_android_rounded,
                color: isAssigned ? AppTheme.skyBlue : AppTheme.textMuted,
              ),
              title: Text('${d['device_id']} • ${d['device_name']}'),
              subtitle: Text(
                isAssigned
                    ? 'Assigned to Ticket #$assignedTicketId'
                    : 'Available in tracker pool',
                style: const TextStyle(fontSize: 12, color: AppTheme.textMuted),
              ),
              trailing: isAssigned
                  ? Wrap(
                      spacing: 4,
                      children: [
                        IconButton(
                          tooltip: 'View on Live Map',
                          icon: const Icon(Icons.map, color: AppTheme.skyBlue),
                          onPressed: () {
                            Navigator.push(
                              context,
                              MaterialPageRoute(
                                builder: (_) => LiveMapScreen(
                                  ticketId: assignedTicketId ?? 0,
                                  ticketUuid: 'Ticket #$assignedTicketId',
                                ),
                              ),
                            );
                          },
                        ),
                        TextButton(
                          onPressed: () async {
                            await ApiService.assignGpsDevice(
                              d['device_id'],
                              assignedTicketId ?? 0,
                              release: true,
                            );
                            _snack('Released ${d['device_id']}');
                            _refresh();
                          },
                          child: const Text('Release'),
                        ),
                      ],
                    )
                  : ElevatedButton(
                      onPressed: activeTickets.isEmpty
                          ? null
                          : () async {
                              final picked = await showDialog<int>(
                                context: context,
                                builder: (dCtx) => SimpleDialog(
                                  title: Text('Pair ${d['device_id']} to Vehicle'),
                                  children: activeTickets.map((rawT) {
                                    final tk = rawT as Map<String, dynamic>;
                                    final vh = (tk['vehicle'] as Map<String, dynamic>?) ?? {};
                                    final sl = (tk['parking_slot'] as Map<String, dynamic>?) ?? {};
                                    return SimpleDialogOption(
                                      onPressed: () => Navigator.pop(dCtx, tk['id'] as int),
                                      child: Text('${vh['license_plate'] ?? tk['ticket_uuid']} • Slot ${sl['slot_number'] ?? 'Pending'}'),
                                    );
                                  }).toList(),
                                ),
                              );
                              if (picked != null) {
                                await ApiService.assignGpsDevice(d['device_id'], picked);
                                _snack('Assigned ${d['device_id']} to Ticket #$picked');
                                _refresh();
                              }
                            },
                      child: const Text('Pair'),
                    ),
            ),
          );
        }),
      ],
    );
  }
}
