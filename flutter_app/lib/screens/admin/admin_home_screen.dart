import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../core/app_theme.dart';
import '../../providers/auth_provider.dart';
import '../../services/api_service.dart';
import '../tracking/live_map_screen.dart';
import '../tracking/vehicle_gps_tracker_screen.dart';

class AdminHomeScreen extends StatefulWidget {
  const AdminHomeScreen({super.key});

  @override
  State<AdminHomeScreen> createState() => _AdminHomeScreenState();
}

class _AdminHomeScreenState extends State<AdminHomeScreen> {
  int _tab = 0;
  bool _loading = true;

  Map<String, dynamic> _kpis = {};
  Map<String, dynamic> _reportData = {};
  String _reportPeriod = 'daily';

  List<dynamic> _zones = [];
  List<dynamic> _slots = [];
  List<dynamic> _staffList = [];
  List<dynamic> _history = [];
  List<dynamic> _alerts = [];

  final _historySearchCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  @override
  void dispose() {
    _historySearchCtrl.dispose();
    super.dispose();
  }

  Future<void> _refresh() async {
    setState(() => _loading = true);
    try {
      final results = await Future.wait([
        ApiService.getAdminKpis(),
        ApiService.getAdminReports(_reportPeriod),
        ApiService.getParkingZones(),
        ApiService.getParkingSlots(),
        ApiService.getAdminStaff(),
        ApiService.getAdminHistory(search: _historySearchCtrl.text),
        ApiService.getSecurityAlerts(),
      ]);
      if (!mounted) return;
      setState(() {
        _kpis = results[0] as Map<String, dynamic>;
        _reportData = results[1] as Map<String, dynamic>;
        _zones = results[2] as List<dynamic>;
        _slots = results[3] as List<dynamic>;
        _staffList = results[4] as List<dynamic>;
        _history = results[5] as List<dynamic>;
        _alerts = results[6] as List<dynamic>;
      });
    } catch (e) {
      _snack(e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _switchReportPeriod(String period) async {
    setState(() => _reportPeriod = period);
    try {
      final rep = await ApiService.getAdminReports(period);
      if (mounted) setState(() => _reportData = rep);
    } catch (e) {
      _snack(e.toString(), isError: true);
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

  Future<void> _showAddZoneDialog() async {
    final codeCtrl = TextEditingController();
    final nameCtrl = TextEditingController();
    final floorCtrl = TextEditingController(text: 'Ground');
    await showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppTheme.surfaceCard,
        title: const Text('Add Parking Zone'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(controller: codeCtrl, decoration: const InputDecoration(labelText: 'Zone Code (e.g. C, VIP2)')),
            const SizedBox(height: 10),
            TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Zone Name')),
            const SizedBox(height: 10),
            TextField(controller: floorCtrl, decoration: const InputDecoration(labelText: 'Floor Level')),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          ElevatedButton(
            onPressed: () async {
              if (codeCtrl.text.trim().isEmpty || nameCtrl.text.trim().isEmpty) return;
              try {
                await ApiService.createParkingZone(
                  code: codeCtrl.text.trim(),
                  name: nameCtrl.text.trim(),
                  floorLevel: floorCtrl.text.trim(),
                );
                if (ctx.mounted) Navigator.pop(ctx);
                _snack('Zone created!');
                _refresh();
              } catch (e) {
                _snack(e.toString(), isError: true);
              }
            },
            child: const Text('Create Zone'),
          ),
        ],
      ),
    );
  }

  Future<void> _showAddSlotDialog() async {
    final numCtrl = TextEditingController();
    String zoneCode = _zones.isNotEmpty ? (_zones.first['code'] ?? 'A').toString() : 'A';
    String floor = _zones.isNotEmpty ? (_zones.first['floor_level'] ?? 'Ground').toString() : 'Ground';
    String slotType = 'Standard';

    await showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => AlertDialog(
          backgroundColor: AppTheme.surfaceCard,
          title: const Text('Add Parking Slot'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: numCtrl, decoration: const InputDecoration(labelText: 'Slot Number (e.g. A-115)')),
              const SizedBox(height: 10),
              if (_zones.isNotEmpty)
                DropdownButtonFormField<String>(
                  initialValue: zoneCode,
                  dropdownColor: AppTheme.surfaceElevated,
                  decoration: const InputDecoration(labelText: 'Parking Zone'),
                  items: _zones
                      .map((z) => DropdownMenuItem<String>(
                            value: z['code'].toString(),
                            child: Text('Zone ${z['code']} (${z['floor_level']})'),
                          ))
                      .toList(),
                  onChanged: (v) {
                    if (v == null) return;
                    final found = _zones.firstWhere((z) => z['code'] == v);
                    setModalState(() {
                      zoneCode = v;
                      floor = (found['floor_level'] ?? 'Ground').toString();
                    });
                  },
                ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                initialValue: slotType,
                dropdownColor: AppTheme.surfaceElevated,
                decoration: const InputDecoration(labelText: 'Slot Type'),
                items: const [
                  DropdownMenuItem(value: 'Standard', child: Text('Standard')),
                  DropdownMenuItem(value: 'VIP', child: Text('VIP')),
                  DropdownMenuItem(value: 'EV', child: Text('EV')),
                ],
                onChanged: (v) => setModalState(() => slotType = v ?? 'Standard'),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
            ElevatedButton(
              onPressed: () async {
                if (numCtrl.text.trim().isEmpty) return;
                try {
                  await ApiService.createParkingSlot(
                    slotNumber: numCtrl.text.trim(),
                    section: zoneCode,
                    floorLevel: floor,
                    slotType: slotType,
                  );
                  if (ctx.mounted) Navigator.pop(ctx);
                  _snack('Slot created!');
                  _refresh();
                } catch (e) {
                  _snack(e.toString(), isError: true);
                }
              },
              child: const Text('Create Slot'),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _showAddStaffDialog() async {
    final nameCtrl = TextEditingController();
    final emailCtrl = TextEditingController();
    final phoneCtrl = TextEditingController();
    final passCtrl = TextEditingController();

    await showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppTheme.surfaceCard,
        title: const Text('Add Valet Staff Member'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Full Name *')),
              const SizedBox(height: 10),
              TextField(controller: emailCtrl, decoration: const InputDecoration(labelText: 'Work Email *')),
              const SizedBox(height: 10),
              TextField(controller: phoneCtrl, decoration: const InputDecoration(labelText: 'Mobile Number')),
              const SizedBox(height: 10),
              TextField(controller: passCtrl, obscureText: true, decoration: const InputDecoration(labelText: 'Initial Password (min 6 chars) *')),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          ElevatedButton(
            onPressed: () async {
              if (nameCtrl.text.trim().isEmpty || emailCtrl.text.trim().isEmpty || passCtrl.text.length < 6) {
                _snack('Enter name, valid email, and password (min 6 chars).', isError: true);
                return;
              }
              try {
                await ApiService.createAdminStaff(
                  fullName: nameCtrl.text.trim(),
                  email: emailCtrl.text.trim(),
                  password: passCtrl.text,
                  phoneNumber: phoneCtrl.text.trim().isEmpty ? null : phoneCtrl.text.trim(),
                );
                if (ctx.mounted) Navigator.pop(ctx);
                _snack('Valet staff added!');
                _refresh();
              } catch (e) {
                _snack(e.toString(), isError: true);
              }
            },
            child: const Text('Onboard Staff'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    if (!auth.isAdmin) {
      return Scaffold(
        body: Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.lock_outline, size: 48, color: AppTheme.alertCoral),
              const SizedBox(height: 12),
              const Text('Management Access Required'),
              const SizedBox(height: 12),
              ElevatedButton(
                onPressed: () => auth.logout(),
                child: const Text('Switch Account'),
              ),
            ],
          ),
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Management Dashboard', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
            Text(
              auth.user?.fullName ?? 'Manager',
              style: const TextStyle(fontSize: 11.5, color: AppTheme.skyBlue, fontWeight: FontWeight.w500),
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Vehicle GPS Beacon Mode',
            icon: const Icon(Icons.satellite_alt_rounded),
            onPressed: () {
              Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const VehicleGpsTrackerScreen()),
              );
            },
          ),
          IconButton(tooltip: 'Refresh', onPressed: _refresh, icon: const Icon(Icons.refresh)),
          IconButton(
            tooltip: 'Logout',
            onPressed: () => context.read<AuthProvider>().logout(),
            icon: const Icon(Icons.logout_rounded),
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator(color: AppTheme.skyBlue))
          : IndexedStack(
              index: _tab,
              children: [
                _buildOverviewTab(),
                _buildZonesSlotsTab(),
                _buildStaffTab(),
                _buildReportsTab(),
                _buildHistorySecurityTab(),
              ],
            ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.dashboard_rounded), label: 'Overview'),
          NavigationDestination(icon: Icon(Icons.grid_view_rounded), label: 'Zones/Slots'),
          NavigationDestination(icon: Icon(Icons.badge_rounded), label: 'Staff'),
          NavigationDestination(icon: Icon(Icons.assessment_rounded), label: 'Reports'),
          NavigationDestination(icon: Icon(Icons.history_rounded), label: 'History'),
        ],
      ),
    );
  }

  Widget _buildOverviewTab() {
    final kpiCards = [
      ('Total Vehicles Registered', '${_kpis['total_vehicles'] ?? 0}', Icons.directions_car_filled, AppTheme.skyBlue),
      ('Currently Parked Vehicles', '${_kpis['currently_parked'] ?? 0}', Icons.local_parking_rounded, AppTheme.emeraldGreen),
      ('Available Parking Spaces', '${_kpis['available_slots'] ?? 0}', Icons.check_circle_outline, const Color(0xFF34D399)),
      ('Occupied Parking Spaces', '${_kpis['occupied_slots'] ?? 0}', Icons.car_rental_rounded, AppTheme.amberWarning),
      ('Pending Pickup Requests', '${_kpis['pending_pickup_requests'] ?? 0}', Icons.notifications_active_rounded, AppTheme.alertCoral),
      ('Completed Handovers', '${_kpis['completed_handovers'] ?? 0}', Icons.verified_rounded, const Color(0xFF818CF8)),
    ];

    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              gradient: AppTheme.heroCardGradient,
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: AppTheme.borderNavy),
            ),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Facility Occupancy', style: TextStyle(fontSize: 12, color: AppTheme.textMuted)),
                    Text(
                      '${_kpis['occupancy_rate'] ?? 0}% (${_kpis['occupied_slots'] ?? 0}/${_kpis['total_slots'] ?? 0} bays)',
                      style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w900, color: AppTheme.skyBlue),
                    ),
                  ],
                ),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    const Text('Avg Retrieval', style: TextStyle(fontSize: 12, color: AppTheme.textMuted)),
                    Text(
                      '${_kpis['avg_retrieval_time_mins'] ?? 0} min',
                      style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          GridView.builder(
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
              crossAxisCount: 2,
              childAspectRatio: 1.32,
              crossAxisSpacing: 12,
              mainAxisSpacing: 12,
            ),
            itemCount: kpiCards.length,
            itemBuilder: (_, i) {
              final (label, val, icon, color) = kpiCards[i];
              return Card(
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Icon(icon, color: color, size: 24),
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(val, style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w900)),
                          Text(label, style: const TextStyle(fontSize: 11.5, color: AppTheme.textMuted)),
                        ],
                      ),
                    ],
                  ),
                ),
              );
            },
          ),
          const SizedBox(height: 14),
          Card(
            child: ListTile(
              leading: const Icon(Icons.shield_outlined, color: AppTheme.alertCoral),
              title: Text('Active Security Alerts: ${_kpis['active_alerts'] ?? 0}'),
              subtitle: Text('Active Staff Members: ${_kpis['total_staff'] ?? 0}'),
              trailing: TextButton(
                onPressed: () => setState(() => _tab = 4),
                child: const Text('Inspect'),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildZonesSlotsTab() {
    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              Expanded(
                child: ElevatedButton.icon(
                  onPressed: _showAddZoneDialog,
                  icon: const Icon(Icons.add_location_alt_outlined, size: 18),
                  label: const Text('Add Zone'),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF0284C7)),
                  onPressed: _showAddSlotDialog,
                  icon: const Icon(Icons.add_box_outlined, size: 18),
                  label: const Text('Add Slot'),
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          const Text('Parking Zones & Floors', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
          const SizedBox(height: 8),
          ..._zones.map((raw) {
            final z = raw as Map<String, dynamic>;
            final code = (z['code'] ?? '').toString();
            final zoneSlots = _slots.where((s) => s['section'] == code).toList();
            final occ = zoneSlots.where((s) => s['status'] == 'occupied').length;
            return Card(
              margin: const EdgeInsets.only(bottom: 10),
              child: ListTile(
                leading: CircleAvatar(
                  backgroundColor: AppTheme.softBlueTint,
                  child: Text(code, style: const TextStyle(fontWeight: FontWeight.w800, color: AppTheme.skyBlue)),
                ),
                title: Text((z['name'] ?? 'Zone $code').toString(), style: const TextStyle(fontWeight: FontWeight.w700)),
                subtitle: Text('Floor: ${z['floor_level']} • $occ/${zoneSlots.length} occupied'),
              ),
            );
          }),
          const SizedBox(height: 14),
          const Text('All Parking Slots (Tap to toggle maintenance)', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w800)),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: _slots.map((raw) {
              final s = raw as Map<String, dynamic>;
              final st = (s['status'] ?? 'available').toString();
              final c = AppTheme.statusColor(st);
              return InkWell(
                onTap: st == 'occupied'
                    ? null
                    : () async {
                        await ApiService.toggleSlotStatus(s['id']);
                        _refresh();
                      },
                onLongPress: st == 'occupied'
                    ? null
                    : () async {
                        await ApiService.deleteParkingSlot(s['id']);
                        _snack('Deleted slot ${s['slot_number']}');
                        _refresh();
                      },
                child: Container(
                  width: 96,
                  padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 8),
                  decoration: BoxDecoration(
                    color: c.withValues(alpha: 0.14),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: c.withValues(alpha: 0.55)),
                  ),
                  child: Column(
                    children: [
                      Text((s['slot_number'] ?? '').toString(), style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13)),
                      Text(st.toUpperCase(), style: TextStyle(fontSize: 9.5, fontWeight: FontWeight.w800, color: c)),
                    ],
                  ),
                ),
              );
            }).toList(),
          ),
        ],
      ),
    );
  }

  Widget _buildStaffTab() {
    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          ElevatedButton.icon(
            onPressed: _showAddStaffDialog,
            icon: const Icon(Icons.person_add_alt_1_rounded),
            label: const Text('Add New Valet Staff'),
          ),
          const SizedBox(height: 14),
          ..._staffList.map((raw) {
            final st = raw as Map<String, dynamic>;
            final u = (st['user'] as Map<String, dynamic>?) ?? {};
            final shift = (st['shift_status'] ?? 'active').toString();
            final isActive = u['is_active'] != false;

            return Card(
              margin: const EdgeInsets.only(bottom: 10),
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                (u['full_name'] ?? 'Valet Staff').toString(),
                                style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15),
                              ),
                              Text(
                                '${st['employee_code']} • ${u['email'] ?? ''}',
                                style: const TextStyle(fontSize: 12, color: AppTheme.textMuted),
                              ),
                            ],
                          ),
                        ),
                        Switch.adaptive(
                          value: isActive,
                          onChanged: (val) async {
                            await ApiService.updateAdminStaff(st['id'], isActive: val);
                            _refresh();
                          },
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        Text(
                          'Retrievals: ${st['total_retrievals'] ?? 0} • Rating: ${st['rating'] ?? 5.0}★',
                          style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary),
                        ),
                        const Spacer(),
                        DropdownButton<String>(
                          value: shift,
                          dropdownColor: AppTheme.surfaceElevated,
                          underline: const SizedBox.shrink(),
                          items: const [
                            DropdownMenuItem(value: 'active', child: Text('Active', style: TextStyle(fontSize: 12))),
                            DropdownMenuItem(value: 'on_break', child: Text('On Break', style: TextStyle(fontSize: 12))),
                            DropdownMenuItem(value: 'off_duty', child: Text('Off Duty', style: TextStyle(fontSize: 12))),
                          ],
                          onChanged: (val) async {
                            if (val == null) return;
                            await ApiService.updateAdminStaff(st['id'], shiftStatus: val);
                            _refresh();
                          },
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            );
          }),
        ],
      ),
    );
  }

  Widget _buildReportsTab() {
    final zonesBreakdown = (_reportData['zone_breakdown'] as List<dynamic>?) ?? [];
    final handovers = (_reportData['recent_handovers'] as List<dynamic>?) ?? [];

    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: 'daily', label: Text('Daily')),
              ButtonSegment(value: 'weekly', label: Text('Weekly')),
              ButtonSegment(value: 'monthly', label: Text('Monthly')),
            ],
            selected: {_reportPeriod},
            onSelectionChanged: (s) => _switchReportPeriod(s.first),
          ),
          const SizedBox(height: 14),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    (_reportData['label'] ?? 'Operations Report').toString(),
                    style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800),
                  ),
                  const SizedBox(height: 12),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      _repStat('Check-Ins', '${_reportData['total_checkins'] ?? 0}', AppTheme.skyBlue),
                      _repStat('Handovers', '${_reportData['completed_handovers'] ?? 0}', AppTheme.emeraldGreen),
                      _repStat('Revenue', 'Rs.${_reportData['total_revenue'] ?? 0}', AppTheme.amberWarning),
                      _repStat('Avg Stay', '${_reportData['avg_parking_duration_mins'] ?? 0}m', const Color(0xFF818CF8)),
                    ],
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),
          const Text('Zone Occupancy Table', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
          const SizedBox(height: 8),
          Card(
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: DataTable(
                columns: const [
                  DataColumn(label: Text('Zone')),
                  DataColumn(label: Text('Floor')),
                  DataColumn(label: Text('Total')),
                  DataColumn(label: Text('Occupied')),
                  DataColumn(label: Text('Available')),
                ],
                rows: zonesBreakdown.map((raw) {
                  final z = raw as Map<String, dynamic>;
                  return DataRow(cells: [
                    DataCell(Text('${z['zone']}')),
                    DataCell(Text('${z['floor']}')),
                    DataCell(Text('${z['total']}')),
                    DataCell(Text('${z['occupied']}')),
                    DataCell(Text('${z['available']}')),
                  ]);
                }).toList(),
              ),
            ),
          ),
          const SizedBox(height: 16),
          const Text('Completed Handovers', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
          const SizedBox(height: 8),
          if (handovers.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(16),
                child: Text('No handovers recorded in this period.', style: TextStyle(color: AppTheme.textMuted)),
              ),
            )
          else
            ...handovers.map((raw) {
              final h = raw as Map<String, dynamic>;
              return Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: ListTile(
                  leading: const Icon(Icons.verified_rounded, color: AppTheme.emeraldGreen),
                  title: Text('${h['license_plate']} • ${h['vehicle']}'),
                  subtitle: Text('${h['customer_name']} • Slot ${h['released_slot']} • ${h['duration_minutes']} min'),
                  trailing: Text(
                    (h['verification_method'] ?? 'pin').toString().toUpperCase(),
                    style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w800, color: AppTheme.skyBlue),
                  ),
                ),
              );
            }),
        ],
      ),
    );
  }

  Widget _repStat(String label, String val, Color color) {
    return Column(
      children: [
        Text(val, style: TextStyle(fontSize: 17, fontWeight: FontWeight.w900, color: color)),
        Text(label, style: const TextStyle(fontSize: 11, color: AppTheme.textMuted)),
      ],
    );
  }

  Widget _buildHistorySecurityTab() {
    final q = _historySearchCtrl.text.trim().toLowerCase();
    final filteredHistory = _history.where((raw) {
      if (q.isEmpty) return true;
      final h = raw as Map<String, dynamic>;
      return (h['license_plate'] ?? '').toString().toLowerCase().contains(q) ||
          (h['ticket_uuid'] ?? '').toString().toLowerCase().contains(q) ||
          (h['customer_name'] ?? '').toString().toLowerCase().contains(q);
    }).toList();

    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const Text('Vehicle Search & Parking History', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
          const SizedBox(height: 8),
          TextField(
            controller: _historySearchCtrl,
            onChanged: (_) => setState(() {}),
            decoration: const InputDecoration(
              hintText: 'Search registration number, ticket ID, customer...',
              prefixIcon: Icon(Icons.search_rounded),
            ),
          ),
          const SizedBox(height: 10),
          ...filteredHistory.take(25).map((raw) {
            final h = raw as Map<String, dynamic>;
            final status = (h['status'] ?? '').toString();
            final c = AppTheme.statusColor(status);
            return Card(
              margin: const EdgeInsets.only(bottom: 8),
              child: ListTile(
                title: Text('${h['license_plate']} • ${h['brand']} ${h['model']}', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13.5)),
                subtitle: Text(
                  '${h['ticket_uuid']} • ${h['customer_name']} (${h['customer_phone']})\n'
                  'Slot ${h['slot_number']} • Photos: ${h['photos_count']}',
                  style: const TextStyle(fontSize: 11.5, color: AppTheme.textMuted),
                ),
                trailing: Text(
                  AppTheme.statusLabel(status),
                  style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: c),
                ),
              ),
            );
          }),
          const SizedBox(height: 18),
          const Text('Security & Joyride Alerts', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
          const SizedBox(height: 8),
          ..._alerts.take(15).map((raw) {
            final a = raw as Map<String, dynamic>;
            final resolved = a['status'] == 'resolved';
            return Card(
              margin: const EdgeInsets.only(bottom: 8),
              child: ListTile(
                leading: Icon(Icons.security_rounded, color: resolved ? AppTheme.emeraldGreen : AppTheme.alertCoral),
                title: Text((a['title'] ?? a['alert_type'] ?? 'Alert').toString(), style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
                subtitle: Text((a['description'] ?? '').toString(), style: const TextStyle(fontSize: 11.5, color: AppTheme.textMuted)),
                trailing: Wrap(
                  spacing: 4,
                  children: [
                    if (a['ticket_id'] != null)
                      IconButton(
                        icon: const Icon(Icons.map, color: AppTheme.skyBlue),
                        onPressed: () {
                          Navigator.push(
                            context,
                            MaterialPageRoute(
                              builder: (_) => LiveMapScreen(
                                ticketId: a['ticket_id'],
                                ticketUuid: 'Ticket #${a['ticket_id']}',
                              ),
                            ),
                          );
                        },
                      ),
                    if (!resolved)
                      TextButton(
                        onPressed: () async {
                          await ApiService.resolveAlert(a['id'], 'Verified by Management');
                          _snack('Alert resolved');
                          _refresh();
                        },
                        child: const Text('Resolve'),
                      ),
                  ],
                ),
              ),
            );
          }),
        ],
      ),
    );
  }
}
