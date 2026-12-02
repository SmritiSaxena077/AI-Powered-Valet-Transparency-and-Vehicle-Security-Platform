import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';
import '../../core/app_theme.dart';
import '../../providers/auth_provider.dart';
import '../../services/api_service.dart';
import '../../widgets/settings_sheet.dart';
import '../staff/ticket_detail_sheet.dart';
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
  DateTime _reportDate = DateTime.now();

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

  String get _formattedReportDate => DateFormat('yyyy-MM-dd').format(_reportDate);

  Future<void> _refresh() async {
    setState(() => _loading = true);
    try {
      final results = await Future.wait([
        ApiService.getAdminKpis(),
        ApiService.getAdminReports(_reportPeriod, dateStr: _formattedReportDate),
        ApiService.getParkingZones(includeInactive: true),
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
      final rep = await ApiService.getAdminReports(period, dateStr: _formattedReportDate);
      if (mounted) setState(() => _reportData = rep);
    } catch (e) {
      _snack(e.toString(), isError: true);
    }
  }

  Future<void> _pickReportDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _reportDate,
      firstDate: DateTime(2024),
      lastDate: DateTime.now().add(const Duration(days: 1)),
    );
    if (picked != null) {
      setState(() => _reportDate = picked);
      await _switchReportPeriod(_reportPeriod);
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

  Future<void> _showAddOrEditZoneDialog({Map<String, dynamic>? existingZone}) async {
    final isEdit = existingZone != null;
    final codeCtrl = TextEditingController(text: isEdit ? (existingZone['code'] ?? '').toString() : '');
    final nameCtrl = TextEditingController(text: isEdit ? (existingZone['name'] ?? '').toString() : '');
    final floorCtrl = TextEditingController(text: isEdit ? (existingZone['floor_level'] ?? 'Ground').toString() : 'Ground');
    final descCtrl = TextEditingController(text: isEdit ? (existingZone['description'] ?? '').toString() : '');

    bool saving = false;
    String? dialogErr;

    await showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => AlertDialog(
          backgroundColor: AppTheme.cardBg(ctx),
          title: Text(isEdit ? 'Edit Zone ${existingZone['code']}' : 'Add Parking Zone'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (!isEdit) ...[
                  TextField(controller: codeCtrl, decoration: const InputDecoration(labelText: 'Zone Code (e.g. C, VIP2) *')),
                  const SizedBox(height: 10),
                ],
                TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Zone Name *')),
                const SizedBox(height: 10),
                TextField(controller: floorCtrl, decoration: const InputDecoration(labelText: 'Floor Level *')),
                const SizedBox(height: 10),
                TextField(controller: descCtrl, decoration: const InputDecoration(labelText: 'Description (Optional)')),
                if (dialogErr != null) ...[
                  const SizedBox(height: 10),
                  Text(dialogErr!, style: const TextStyle(fontSize: 12, color: AppTheme.alertCoral)),
                ],
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: saving ? null : () => Navigator.pop(ctx), child: const Text('Cancel')),
            ElevatedButton(
              onPressed: saving
                  ? null
                  : () async {
                      if ((!isEdit && codeCtrl.text.trim().isEmpty) || nameCtrl.text.trim().isEmpty) {
                        setModalState(() => dialogErr = 'Zone code and name are required.');
                        return;
                      }
                      setModalState(() {
                        saving = true;
                        dialogErr = null;
                      });
                      try {
                        if (isEdit) {
                          await ApiService.updateParkingZone(
                            existingZone['id'] as int,
                            name: nameCtrl.text.trim(),
                            floorLevel: floorCtrl.text.trim(),
                            description: descCtrl.text.trim(),
                          );
                        } else {
                          await ApiService.createParkingZone(
                            code: codeCtrl.text.trim(),
                            name: nameCtrl.text.trim(),
                            floorLevel: floorCtrl.text.trim(),
                            description: descCtrl.text.trim(),
                          );
                        }
                        if (ctx.mounted) Navigator.pop(ctx);
                        _snack(isEdit ? 'Zone updated!' : 'Zone created!');
                        _refresh();
                      } catch (e) {
                        setModalState(() {
                          saving = false;
                          dialogErr = e.toString();
                        });
                      }
                    },
              child: saving
                  ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                  : Text(isEdit ? 'Save Zone' : 'Create Zone'),
            ),
          ],
        ),
      ),
    );
    codeCtrl.dispose();
    nameCtrl.dispose();
    floorCtrl.dispose();
    descCtrl.dispose();
  }

  Future<void> _showAddSlotDialog() async {
    final numCtrl = TextEditingController();
    final activeZones = _zones.where((z) => z['is_active'] != false).toList();
    String zoneCode = activeZones.isNotEmpty ? (activeZones.first['code'] ?? 'A').toString() : 'A';
    String floor = activeZones.isNotEmpty ? (activeZones.first['floor_level'] ?? 'Ground').toString() : 'Ground';
    String slotType = 'Standard';
    bool saving = false;
    String? dialogErr;

    await showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => AlertDialog(
          backgroundColor: AppTheme.cardBg(ctx),
          title: const Text('Add Parking Slot'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: numCtrl, decoration: const InputDecoration(labelText: 'Slot Number (e.g. A-115) *')),
              const SizedBox(height: 10),
              if (activeZones.isNotEmpty)
                DropdownButtonFormField<String>(
                  initialValue: zoneCode,
                  decoration: const InputDecoration(labelText: 'Parking Zone'),
                  items: activeZones
                      .map((z) => DropdownMenuItem<String>(
                            value: z['code'].toString(),
                            child: Text('Zone ${z['code']} (${z['floor_level']})'),
                          ))
                      .toList(),
                  onChanged: (v) {
                    if (v == null) return;
                    final found = activeZones.firstWhere((z) => z['code'] == v);
                    setModalState(() {
                      zoneCode = v;
                      floor = (found['floor_level'] ?? 'Ground').toString();
                    });
                  },
                ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                initialValue: slotType,
                decoration: const InputDecoration(labelText: 'Slot Type'),
                items: const [
                  DropdownMenuItem(value: 'Standard', child: Text('Standard')),
                  DropdownMenuItem(value: 'VIP', child: Text('VIP')),
                  DropdownMenuItem(value: 'EV', child: Text('EV')),
                ],
                onChanged: (v) => setModalState(() => slotType = v ?? 'Standard'),
              ),
              if (dialogErr != null) ...[
                const SizedBox(height: 10),
                Text(dialogErr!, style: const TextStyle(fontSize: 12, color: AppTheme.alertCoral)),
              ],
            ],
          ),
          actions: [
            TextButton(onPressed: saving ? null : () => Navigator.pop(ctx), child: const Text('Cancel')),
            ElevatedButton(
              onPressed: saving
                  ? null
                  : () async {
                      if (numCtrl.text.trim().isEmpty) {
                        setModalState(() => dialogErr = 'Enter a slot number.');
                        return;
                      }
                      setModalState(() {
                        saving = true;
                        dialogErr = null;
                      });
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
                        setModalState(() {
                          saving = false;
                          dialogErr = e.toString();
                        });
                      }
                    },
              child: const Text('Create Slot'),
            ),
          ],
        ),
      ),
    );
    numCtrl.dispose();
  }

  Future<void> _showAddOrEditStaffDialog({Map<String, dynamic>? existingStaff}) async {
    final isEdit = existingStaff != null;
    final u = (existingStaff?['user'] as Map<String, dynamic>?) ?? {};
    final nameCtrl = TextEditingController(text: isEdit ? (u['full_name'] ?? '').toString() : '');
    final emailCtrl = TextEditingController(text: isEdit ? (u['email'] ?? '').toString() : '');
    final phoneCtrl = TextEditingController(text: isEdit ? (existingStaff['phone_number'] ?? '').toString() : '');
    final salaryCtrl = TextEditingController(
      text: (isEdit && existingStaff['salary_inr'] != null) ? existingStaff['salary_inr'].toString() : '',
    );
    final passCtrl = TextEditingController();
    bool saving = false;
    String? dialogErr;

    await showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => AlertDialog(
          backgroundColor: AppTheme.cardBg(ctx),
          title: Text(isEdit ? 'Edit Staff (${existingStaff['employee_code']})' : 'Add Valet Staff Member'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Full Name *')),
                const SizedBox(height: 10),
                if (!isEdit) ...[
                  TextField(controller: emailCtrl, decoration: const InputDecoration(labelText: 'Work Email *')),
                  const SizedBox(height: 10),
                ],
                TextField(controller: phoneCtrl, decoration: const InputDecoration(labelText: 'Mobile Number')),
                const SizedBox(height: 10),
                TextField(
                  controller: salaryCtrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Monthly Salary (INR) — Private'),
                ),
                if (!isEdit) ...[
                  const SizedBox(height: 10),
                  TextField(controller: passCtrl, obscureText: true, decoration: const InputDecoration(labelText: 'Password (min 6 chars) *')),
                ],
                if (dialogErr != null) ...[
                  const SizedBox(height: 10),
                  Text(dialogErr!, style: const TextStyle(fontSize: 12, color: AppTheme.alertCoral)),
                ],
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: saving ? null : () => Navigator.pop(ctx), child: const Text('Cancel')),
            ElevatedButton(
              onPressed: saving
                  ? null
                  : () async {
                      if (nameCtrl.text.trim().isEmpty || (!isEdit && (emailCtrl.text.trim().isEmpty || passCtrl.text.length < 6))) {
                        setModalState(() => dialogErr = 'Fill required fields (min 6 char password).');
                        return;
                      }
                      setModalState(() {
                        saving = true;
                        dialogErr = null;
                      });
                      try {
                        final sal = double.tryParse(salaryCtrl.text.trim());
                        if (isEdit) {
                          await ApiService.updateAdminStaff(
                            existingStaff['id'] as int,
                            fullName: nameCtrl.text.trim(),
                            phoneNumber: phoneCtrl.text.trim().isEmpty ? null : phoneCtrl.text.trim(),
                            salaryInr: sal,
                          );
                        } else {
                          await ApiService.createAdminStaff(
                            fullName: nameCtrl.text.trim(),
                            email: emailCtrl.text.trim(),
                            password: passCtrl.text,
                            phoneNumber: phoneCtrl.text.trim().isEmpty ? null : phoneCtrl.text.trim(),
                            salaryInr: sal,
                          );
                        }
                        if (ctx.mounted) Navigator.pop(ctx);
                        _snack(isEdit ? 'Staff updated!' : 'Valet staff onboarded!');
                        _refresh();
                      } catch (e) {
                        setModalState(() {
                          saving = false;
                          dialogErr = e.toString();
                        });
                      }
                    },
              child: Text(isEdit ? 'Save Changes' : 'Onboard Staff'),
            ),
          ],
        ),
      ),
    );
    nameCtrl.dispose();
    emailCtrl.dispose();
    phoneCtrl.dispose();
    salaryCtrl.dispose();
    passCtrl.dispose();
  }

  Future<void> _showThresholdsDialog() async {
    Map<String, dynamic> cfg = {};
    try {
      cfg = await ApiService.getSecurityThresholds();
    } catch (e) {
      _snack(e.toString(), isError: true);
      return;
    }
    if (!mounted) return;
    final radiusCtrl = TextEditingController(text: '${cfg['geofence_radius_meters'] ?? 400}');
    final speedCtrl = TextEditingController(text: '${cfg['speed_limit_kmh'] ?? 35}');
    final driftCtrl = TextEditingController(text: '${cfg['parked_drift_threshold_meters'] ?? 35}');
    final discCtrl = TextEditingController(text: '${cfg['gps_disconnect_timeout_seconds'] ?? 180}');

    await showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppTheme.cardBg(ctx),
        title: const Text('Joyriding & Geofence Thresholds'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: radiusCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Geofence Radius (m)')),
              const SizedBox(height: 10),
              TextField(controller: speedCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Speed Limit (km/h)')),
              const SizedBox(height: 10),
              TextField(controller: driftCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Parked Drift Guard (m)')),
              const SizedBox(height: 10),
              TextField(controller: discCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'GPS Disconnect Timeout (sec)')),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          ElevatedButton(
            onPressed: () async {
              await ApiService.updateSecurityThresholds({
                'geofence_radius_meters': double.tryParse(radiusCtrl.text) ?? 400.0,
                'speed_limit_kmh': double.tryParse(speedCtrl.text) ?? 35.0,
                'parked_drift_threshold_meters': double.tryParse(driftCtrl.text) ?? 35.0,
                'gps_disconnect_timeout_seconds': int.tryParse(discCtrl.text) ?? 180,
              });
              if (ctx.mounted) Navigator.pop(ctx);
              _snack('Security thresholds saved.');
            },
            child: const Text('Save'),
          ),
        ],
      ),
    );
    radiusCtrl.dispose();
    speedCtrl.dispose();
    driftCtrl.dispose();
    discCtrl.dispose();
  }

  Future<void> _openTicketById(int ticketId) async {
    try {
      final fullTicket = Map<String, dynamic>.from(await ApiService.get('/tickets/$ticketId'));
      if (mounted) {
        await showTicketDetailSheet(context, fullTicket, onUpdated: _refresh);
      }
    } catch (e) {
      _snack(e.toString(), isError: true);
    }
  }

  Future<void> _showPaymentsAndAuditSheet({bool showLogs = false}) async {
    try {
      final list = showLogs ? await ApiService.getAdminLogs() : await ApiService.getAllPayments();
      if (!mounted) return;
      await showModalBottomSheet(
        context: context,
        isScrollControlled: true,
        backgroundColor: AppTheme.cardBg(context),
        shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(24))),
        builder: (ctx) => DraggableScrollableSheet(
          expand: false,
          initialChildSize: 0.78,
          builder: (_, scrollCtrl) => ListView(
            controller: scrollCtrl,
            padding: const EdgeInsets.all(18),
            children: [
              Text(showLogs ? 'System Audit Logs' : 'Payment Records & Receipts',
                  style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
              const SizedBox(height: 12),
              if (list.isEmpty)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 28),
                  child: Center(child: Text('No records found.', style: TextStyle(color: AppTheme.mutedCol(ctx)))),
                )
              else
                ...list.map((raw) {
                  final item = raw as Map<String, dynamic>;
                  if (showLogs) {
                    return Card(
                      margin: const EdgeInsets.only(bottom: 8),
                      child: ListTile(
                        leading: const Icon(Icons.history_edu_rounded, color: AppTheme.skyBlue),
                        title: Text((item['action'] ?? '').toString(), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                        subtitle: Text('${item['details'] ?? ''}\n${item['created_at'] ?? ''}', style: const TextStyle(fontSize: 11.5)),
                      ),
                    );
                  }
                  final st = (item['payment_status'] ?? 'pending').toString();
                  return Card(
                    margin: const EdgeInsets.only(bottom: 8),
                    child: ListTile(
                      leading: Icon(Icons.receipt_long_rounded, color: AppTheme.statusColor(st)),
                      title: Text('${item['receipt_number']} • INR ${item['total_amount']}',
                          style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13.5)),
                      subtitle: Text('${item['license_plate'] ?? '—'} • ${item['customer_name'] ?? '—'} • ${item['payment_method']}',
                          style: const TextStyle(fontSize: 11.5)),
                      trailing: Text(st.toUpperCase(), style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w800, color: AppTheme.statusColor(st))),
                    ),
                  );
                }),
            ],
          ),
        ),
      );
    } catch (e) {
      _snack(e.toString(), isError: true);
    }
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
              const Text('Super Admin Management Access Required'),
              const SizedBox(height: 12),
              ElevatedButton(onPressed: () => auth.logout(), child: const Text('Switch Account')),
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
            const Text('Management Portal', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
            Text(
              'Super Admin • ${auth.user?.fullName ?? 'Manager'}',
              style: const TextStyle(fontSize: 11.5, color: AppTheme.skyBlue, fontWeight: FontWeight.w500),
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Vehicle GPS Beacon Mode',
            icon: const Icon(Icons.satellite_alt_rounded),
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const VehicleGpsTrackerScreen())),
          ),
          IconButton(tooltip: 'Refresh', onPressed: _refresh, icon: const Icon(Icons.refresh)),
          IconButton(tooltip: 'Settings & Theme', onPressed: () => showAppSettingsSheet(context), icon: const Icon(Icons.settings_outlined)),
          IconButton(tooltip: 'Logout', onPressed: () => context.read<AuthProvider>().logout(), icon: const Icon(Icons.logout_rounded)),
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
          NavigationDestination(icon: Icon(Icons.security_rounded), label: 'History'),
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
      ('Total Revenue (Paid)', '₹${_kpis['total_revenue'] ?? 0}', Icons.currency_rupee_rounded, AppTheme.emeraldGreen),
      ('Average Parking Stay', '${_kpis['avg_stay_duration_mins'] ?? 0} min', Icons.timer_outlined, AppTheme.skyBlue),
    ];

    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              gradient: AppTheme.heroGradient(context),
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: AppTheme.borderCol(context)),
            ),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Facility Occupancy', style: TextStyle(fontSize: 12, color: AppTheme.mutedCol(context))),
                      Text(
                        '${_kpis['occupancy_rate'] ?? 0}% (${_kpis['occupied_slots'] ?? 0}/${_kpis['active_total_slots'] ?? _kpis['total_slots'] ?? 0})',
                        style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w900, color: AppTheme.skyBlue),
                      ),
                      Text(
                        'Active Valet Staff: ${_kpis['active_staff'] ?? 0} / ${_kpis['total_staff'] ?? 0}',
                        style: TextStyle(fontSize: 11.5, color: AppTheme.secondaryText(context)),
                      ),
                    ],
                  ),
                ),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Text('Avg Retrieval', style: TextStyle(fontSize: 12, color: AppTheme.mutedCol(context))),
                    Text('${_kpis['avg_retrieval_time_mins'] ?? 0} min', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
                    if ((_kpis['maintenance_slots'] ?? 0) > 0)
                      Text('Maint: ${_kpis['maintenance_slots']}', style: const TextStyle(fontSize: 11, color: AppTheme.amberWarning)),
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
              childAspectRatio: 1.38,
              crossAxisSpacing: 10,
              mainAxisSpacing: 10,
            ),
            itemCount: kpiCards.length,
            itemBuilder: (_, i) {
              final (label, val, icon, color) = kpiCards[i];
              return Card(
                child: Padding(
                  padding: const EdgeInsets.all(13),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Icon(icon, color: color, size: 22),
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          FittedBox(fit: BoxFit.scaleDown, child: Text(val, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w900))),
                          Text(label, maxLines: 2, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 11, color: AppTheme.mutedCol(context))),
                        ],
                      ),
                    ],
                  ),
                ),
              );
            },
          ),
          const SizedBox(height: 12),
          Card(
            child: ListTile(
              leading: const Icon(Icons.shield_outlined, color: AppTheme.alertCoral),
              title: Text('Unresolved Security Alerts: ${_kpis['active_alerts'] ?? 0}'),
              subtitle: const Text('Tap Inspect to manage joyriding alerts or vehicle history'),
              trailing: TextButton(onPressed: () => setState(() => _tab = 4), child: const Text('Inspect')),
            ),
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: () => _showPaymentsAndAuditSheet(showLogs: false),
                  icon: const Icon(Icons.receipt_long_rounded, size: 17),
                  label: const Text('Payment Records'),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: () => _showPaymentsAndAuditSheet(showLogs: true),
                  icon: const Icon(Icons.fact_check_outlined, size: 17),
                  label: const Text('Audit Logs'),
                ),
              ),
            ],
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
                  onPressed: () => _showAddOrEditZoneDialog(),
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
            final active = z['is_active'] != false;
            final zoneSlots = _slots.where((s) => s['section'] == code).toList();
            final occ = zoneSlots.where((s) => s['status'] == 'occupied').length;
            return Card(
              margin: const EdgeInsets.only(bottom: 10),
              child: ListTile(
                leading: CircleAvatar(
                  backgroundColor: active ? AppTheme.softBlueTint : Colors.grey.withValues(alpha: 0.2),
                  child: Text(code, style: TextStyle(fontWeight: FontWeight.w800, color: active ? AppTheme.skyBlue : AppTheme.mutedCol(context))),
                ),
                title: Text(
                  '${z['name'] ?? 'Zone $code'}${active ? '' : ' (INACTIVE)'}',
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
                subtitle: Text('Floor: ${z['floor_level']} • $occ/${zoneSlots.length} occupied'),
                trailing: PopupMenuButton<String>(
                  onSelected: (choice) async {
                    try {
                      if (choice == 'edit') {
                        await _showAddOrEditZoneDialog(existingZone: z);
                      } else if (choice == 'toggle') {
                        await ApiService.updateParkingZone(z['id'] as int, isActive: !active);
                        _snack(active ? 'Zone deactivated.' : 'Zone activated.');
                        _refresh();
                      } else if (choice == 'delete') {
                        await ApiService.deleteParkingZone(z['id'] as int);
                        _snack('Zone deleted.');
                        _refresh();
                      }
                    } catch (e) {
                      _snack(e.toString(), isError: true);
                    }
                  },
                  itemBuilder: (_) => [
                    const PopupMenuItem(value: 'edit', child: Text('Edit Zone / Floor')),
                    PopupMenuItem(value: 'toggle', child: Text(active ? 'Deactivate Zone' : 'Activate Zone')),
                    const PopupMenuItem(value: 'delete', child: Text('Delete Zone')),
                  ],
                ),
              ),
            );
          }),
          const SizedBox(height: 14),
          const Text('All Parking Slots (Tap maintenance • Long-press delete)', style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w800)),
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
                        try {
                          await ApiService.deleteParkingSlot(s['id']);
                          _snack('Deleted slot ${s['slot_number']}');
                          _refresh();
                        } catch (e) {
                          _snack(e.toString(), isError: true);
                        }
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
            onPressed: () => _showAddOrEditStaffDialog(),
            icon: const Icon(Icons.person_add_alt_1_rounded),
            label: const Text('Add New Valet Staff'),
          ),
          const SizedBox(height: 14),
          if (_staffList.isEmpty)
            const Card(child: Padding(padding: EdgeInsets.all(20), child: Center(child: Text('No valet staff accounts yet.'))))
          else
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
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text((u['full_name'] ?? 'Valet Staff').toString(), style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                                Text(
                                  '${st['employee_code']} • ${u['email'] ?? ''}${st['salary_inr'] != null ? ' • ₹${st['salary_inr']}/mo' : ''}',
                                  style: TextStyle(fontSize: 11.5, color: AppTheme.mutedCol(context)),
                                ),
                              ],
                            ),
                          ),
                          Switch.adaptive(
                            value: isActive,
                            onChanged: (val) async {
                              try {
                                await ApiService.updateAdminStaff(st['id'], isActive: val);
                                _refresh();
                              } catch (e) {
                                _snack(e.toString(), isError: true);
                              }
                            },
                          ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Wrap(
                        spacing: 8,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          Text('Retrievals: ${st['total_retrievals'] ?? 0}', style: const TextStyle(fontSize: 12)),
                          DropdownButton<String>(
                            value: shift,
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
                          TextButton.icon(
                            onPressed: () => _showAddOrEditStaffDialog(existingStaff: st),
                            icon: const Icon(Icons.edit_outlined, size: 16),
                            label: const Text('Edit'),
                          ),
                          TextButton.icon(
                            onPressed: () async {
                              final confirm = await showDialog<bool>(
                                context: context,
                                builder: (c) => AlertDialog(
                                  title: const Text('Remove Staff Account?'),
                                  content: Text('Remove ${u['full_name']} (${st['employee_code']})? Historical tickets remain preserved.'),
                                  actions: [
                                    TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
                                    ElevatedButton(
                                      style: ElevatedButton.styleFrom(backgroundColor: AppTheme.alertCoral),
                                      onPressed: () => Navigator.pop(c, true),
                                      child: const Text('Remove'),
                                    ),
                                  ],
                                ),
                              );
                              if (confirm == true) {
                                try {
                                  await ApiService.deleteAdminStaff(st['id'] as int);
                                  _snack('Staff member removed.');
                                  _refresh();
                                } catch (e) {
                                  _snack(e.toString(), isError: true);
                                }
                              }
                            },
                            icon: const Icon(Icons.delete_outline, size: 16, color: AppTheme.alertCoral),
                            label: const Text('Remove', style: TextStyle(color: AppTheme.alertCoral)),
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
    final staffActivity = (_reportData['staff_activity'] as List<dynamic>?) ?? [];
    final handovers = (_reportData['recent_handovers'] as List<dynamic>?) ?? [];

    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              Expanded(
                child: SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'daily', label: Text('Daily')),
                    ButtonSegment(value: 'weekly', label: Text('Weekly')),
                    ButtonSegment(value: 'monthly', label: Text('Monthly')),
                  ],
                  selected: {_reportPeriod},
                  onSelectionChanged: (s) => _switchReportPeriod(s.first),
                ),
              ),
              const SizedBox(width: 8),
              OutlinedButton.icon(
                onPressed: _pickReportDate,
                icon: const Icon(Icons.calendar_today_outlined, size: 16),
                label: Text(DateFormat('dd MMM').format(_reportDate)),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text((_reportData['label'] ?? 'Operations Report').toString(), style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
                  const SizedBox(height: 12),
                  Wrap(
                    spacing: 18,
                    runSpacing: 12,
                    children: [
                      _repStat('Check-Ins', '${_reportData['total_checkins'] ?? 0}', AppTheme.skyBlue),
                      _repStat('Handovers', '${_reportData['completed_handovers'] ?? 0}', AppTheme.emeraldGreen),
                      _repStat('Revenue (INR)', '₹${_reportData['total_revenue'] ?? 0}', AppTheme.emeraldGreen),
                      _repStat('Avg Stay', '${_reportData['avg_parking_duration_mins'] ?? 0}m', const Color(0xFF818CF8)),
                      _repStat('Parked (Period)', '${_reportData['currently_parked'] ?? 0}', AppTheme.amberWarning),
                      _repStat('Pickups Req.', '${_reportData['pickup_requests'] ?? 0}', AppTheme.alertCoral),
                    ],
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),
          const Text('Parking Zone Occupancy', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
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
          const SizedBox(height: 14),
          const Text('Staff Activity (Selected Period)', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
          const SizedBox(height: 8),
          if (staffActivity.isEmpty)
            const Card(child: Padding(padding: EdgeInsets.all(14), child: Text('No staff activity logged.')))
          else
            ...staffActivity.map((raw) {
              final sa = raw as Map<String, dynamic>;
              return Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: ListTile(
                  leading: const Icon(Icons.badge_outlined, color: AppTheme.skyBlue),
                  title: Text('${sa['full_name']} (${sa['employee_code']})', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13.5)),
                  subtitle: Text('Check-Ins: ${sa['checkins_handled']} • Handovers: ${sa['handovers_completed']}'),
                  trailing: Text((sa['shift_status'] ?? '').toString().toUpperCase(), style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w700)),
                ),
              );
            }),
          const SizedBox(height: 14),
          const Text('Completed Handovers', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
          const SizedBox(height: 8),
          if (handovers.isEmpty)
            Card(child: Padding(padding: const EdgeInsets.all(16), child: Text('No handovers recorded in this period.', style: TextStyle(color: AppTheme.mutedCol(context)))))
          else
            ...handovers.map((raw) {
              final h = raw as Map<String, dynamic>;
              return Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: ListTile(
                  leading: const Icon(Icons.verified_rounded, color: AppTheme.emeraldGreen),
                  title: Text('${h['license_plate']} • ${h['vehicle']}'),
                  subtitle: Text('${h['customer_name']} • Slot ${h['released_slot']} • ${h['duration_minutes']} min'),
                  trailing: Text((h['verification_method'] ?? 'otp').toString().toUpperCase(),
                      style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w800, color: AppTheme.skyBlue)),
                ),
              );
            }),
        ],
      ),
    );
  }

  Widget _repStat(String label, String val, Color color) {
    return SizedBox(
      width: 100,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(val, style: TextStyle(fontSize: 17, fontWeight: FontWeight.w900, color: color)),
          Text(label, style: TextStyle(fontSize: 11, color: AppTheme.mutedCol(context))),
        ],
      ),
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
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Expanded(child: Text('Joyriding & Security Alerts', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800))),
              OutlinedButton.icon(
                onPressed: _showThresholdsDialog,
                icon: const Icon(Icons.tune_rounded, size: 16),
                label: const Text('Thresholds'),
              ),
            ],
          ),
          const SizedBox(height: 8),
          if (_alerts.isEmpty)
            Card(child: Padding(padding: const EdgeInsets.all(16), child: Text('All vehicles normal — zero security alerts.', style: TextStyle(color: AppTheme.mutedCol(context)))))
          else
            ..._alerts.take(20).map((raw) {
              final a = raw as Map<String, dynamic>;
              final st = (a['status'] ?? 'warning').toString();
              final resolved = st == 'resolved';
              final c = AppTheme.statusColor(st);
              return Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(Icons.security_rounded, color: c, size: 18),
                          const SizedBox(width: 6),
                          Expanded(
                            child: Text('${a['license_plate'] ?? '—'} • ${a['ticket_uuid'] ?? 'Alert'}',
                                style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13)),
                          ),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                            decoration: BoxDecoration(color: c.withValues(alpha: 0.16), borderRadius: BorderRadius.circular(8)),
                            child: Text(st.toUpperCase(), style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: c)),
                          ),
                        ],
                      ),
                      const SizedBox(height: 4),
                      Text((a['title'] ?? '').toString(), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12.5)),
                      Text((a['description'] ?? '').toString(), style: TextStyle(fontSize: 11.5, color: AppTheme.mutedCol(context))),
                      if (a['last_latitude'] != null)
                        Text(
                          'Last Loc: ${(a['last_latitude'] as num).toStringAsFixed(5)}, ${(a['last_longitude'] as num).toStringAsFixed(5)} '
                          '• Speed: ${a['speed_kmh'] ?? 0} km/h • Dist: ${a['distance_travelled_meters'] ?? 0} m',
                          style: const TextStyle(fontSize: 11, color: AppTheme.skyBlue),
                        ),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.end,
                        children: [
                          if (a['ticket_id'] != null)
                            TextButton.icon(
                              icon: const Icon(Icons.map_outlined, size: 16),
                              label: const Text('Track'),
                              onPressed: () => Navigator.push(
                                context,
                                MaterialPageRoute(
                                  builder: (_) => LiveMapScreen(
                                    ticketId: a['ticket_id'],
                                    ticketUuid: (a['ticket_uuid'] ?? 'Ticket #${a['ticket_id']}').toString(),
                                    vehiclePlate: a['license_plate']?.toString(),
                                  ),
                                ),
                              ),
                            ),
                          if (!resolved)
                            TextButton(
                              onPressed: () async {
                                await ApiService.resolveAlert(a['id'], 'Verified and resolved by Super Admin');
                                _snack('Alert resolved');
                                _refresh();
                              },
                              child: const Text('Resolve'),
                            ),
                        ],
                      ),
                    ],
                  ),
                ),
              );
            }),
          const SizedBox(height: 16),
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
          if (filteredHistory.isEmpty)
            Card(child: Padding(padding: const EdgeInsets.all(20), child: Center(child: Text('No vehicles registered yet', style: TextStyle(color: AppTheme.mutedCol(context))))))
          else
            ...filteredHistory.take(35).map((raw) {
              final h = raw as Map<String, dynamic>;
              final status = (h['status'] ?? '').toString();
              final c = AppTheme.statusColor(status);
              return Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: ListTile(
                  onTap: () => _openTicketById(h['ticket_id'] as int),
                  title: Text('${h['license_plate']} • ${h['brand']} ${h['model']}', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13.5)),
                  subtitle: Text(
                    '${h['ticket_uuid']} • ${h['customer_name']} (${h['customer_phone']})\n'
                    'Slot ${h['slot_number']} • Photos: ${h['photos_count']} • Pay: ${(h['payment_status'] ?? 'pending').toString().toUpperCase()}',
                    style: TextStyle(fontSize: 11.5, color: AppTheme.mutedCol(context)),
                  ),
                  trailing: Text(AppTheme.statusLabel(status), style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: c)),
                ),
              );
            }),
        ],
      ),
    );
  }
}
