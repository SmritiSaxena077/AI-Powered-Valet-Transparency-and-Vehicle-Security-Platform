import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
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
  List<dynamic> _alerts = [];

  // AI Estimator
  double _distance = 65;
  int _floor = 1;
  int _queueDepth = 3;
  Map<String, dynamic>? _prediction;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  Future<void> _refresh() async {
    setState(() => _loading = true);
    try {
      final results = await Future.wait([
        ApiService.getAdminKpis(),
        ApiService.getSecurityAlerts(),
      ]);
      if (!mounted) return;
      setState(() {
        _kpis = results[0] as Map<String, dynamic>;
        _alerts = results[1] as List<dynamic>;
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
        backgroundColor: isError ? Colors.redAccent : const Color(0xFF06B6D4),
      ),
    );
  }

  Future<void> _runAiEstimate() async {
    try {
      final res = await ApiService.estimateRetrieval({
        'slot_distance_m': _distance,
        'floor_level': _floor,
        'vehicle_type': 'SUV',
        'hour_of_day': DateTime.now().hour,
        'active_queue_depth': _queueDepth,
        'staff_experience_years': 4.0,
      });
      setState(() => _prediction = res);
    } catch (e) {
      _snack(e.toString(), isError: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final user = context.watch<AuthProvider>().user;

    return Scaffold(
      appBar: AppBar(
        title: Text('Admin • ${user?.fullName ?? 'Control'}'),
        actions: [
          IconButton(
            tooltip: 'Vehicle GPS Tracker Mode',
            icon: const Icon(Icons.satellite_alt),
            onPressed: () {
              Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const VehicleGpsTrackerScreen()),
              );
            },
          ),
          IconButton(onPressed: _refresh, icon: const Icon(Icons.refresh)),
          IconButton(
            onPressed: () => context.read<AuthProvider>().logout(),
            icon: const Icon(Icons.logout),
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : IndexedStack(
              index: _tab,
              children: [
                _buildKpisTab(),
                _buildAlertsTab(),
                _buildAiEstimatorTab(),
              ],
            ),
      bottomNavigationBar: NavigationBar(
        backgroundColor: const Color(0xFF0F172A),
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.analytics_outlined), label: 'KPIs'),
          NavigationDestination(icon: Icon(Icons.shield_outlined), label: 'Alerts'),
          NavigationDestination(icon: Icon(Icons.psychology_outlined), label: 'AI Model'),
        ],
      ),
    );
  }

  Widget _buildKpisTab() {
    final items = [
      ('Customers', '${_kpis['total_customers'] ?? 0}', Icons.people),
      ('Vehicles', '${_kpis['total_vehicles'] ?? 0}', Icons.directions_car),
      ('Currently Parked', '${_kpis['currently_parked'] ?? 0}', Icons.local_parking),
      ('Active Alerts', '${_kpis['active_security_alerts'] ?? 0}', Icons.warning_amber),
      ('Avg Retrieval', '${_kpis['avg_retrieval_time_minutes'] ?? 0} min', Icons.timer),
      ('Occupancy', '${_kpis['occupancy_rate'] ?? 0}%', Icons.pie_chart),
    ];

    return GridView.builder(
      padding: const EdgeInsets.all(16),
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: 2,
        childAspectRatio: 1.4,
        crossAxisSpacing: 12,
        mainAxisSpacing: 12,
      ),
      itemCount: items.length,
      itemBuilder: (ctx, i) {
        final (label, val, icon) = items[i];
        return Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Icon(icon, color: const Color(0xFF06B6D4)),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(val, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
                    Text(label, style: const TextStyle(fontSize: 12, color: Colors.white60)),
                  ],
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildAlertsTab() {
    if (_alerts.isEmpty) {
      return const Center(child: Text('No security alerts recorded.'));
    }
    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: _alerts.length,
      itemBuilder: (ctx, i) {
        final a = _alerts[i];
        final resolved = a['status'] == 'resolved';
        return Card(
          margin: const EdgeInsets.only(bottom: 10),
          child: ListTile(
            leading: Icon(
              Icons.security,
              color: resolved ? Colors.green : Colors.redAccent,
            ),
            title: Text(a['title'] ?? a['alert_type'] ?? 'Security Alert'),
            subtitle: Text('${a['severity']?.toString().toUpperCase()} • ${a['description'] ?? ''}'),
            trailing: Wrap(
              spacing: 6,
              children: [
                if (a['ticket_id'] != null)
                  IconButton(
                    tooltip: 'View on Live Map',
                    icon: const Icon(Icons.map, color: Color(0xFF06B6D4)),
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
                resolved
                    ? const Padding(
                        padding: EdgeInsets.all(8.0),
                        child: Icon(Icons.check, color: Colors.green),
                      )
                    : TextButton(
                        onPressed: () async {
                          await ApiService.resolveAlert(a['id'], 'Verified by Admin Mobile');
                          _snack('Alert resolved');
                          _refresh();
                        },
                        child: const Text('Resolve'),
                      ),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildAiEstimatorTab() {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(18),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('Random Forest ETA Predictor', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
                const SizedBox(height: 12),
                Text('Slot Distance: ${_distance.toStringAsFixed(0)} m'),
                Slider(value: _distance, min: 10, max: 150, onChanged: (v) => setState(() => _distance = v)),
                Text('Subterranean Floor: B$_floor'),
                Slider(value: _floor.toDouble(), min: 0, max: 3, divisions: 3, onChanged: (v) => setState(() => _floor = v.toInt())),
                Text('Active Queue Depth: $_queueDepth'),
                Slider(value: _queueDepth.toDouble(), min: 0, max: 15, divisions: 15, onChanged: (v) => setState(() => _queueDepth = v.toInt())),
                const SizedBox(height: 12),
                ElevatedButton(onPressed: _runAiEstimate, child: const Text('Run AI Prediction')),
                if (_prediction != null) ...[
                  const SizedBox(height: 16),
                  Text(
                    'Predicted ETA: ${_prediction!['predicted_eta_minutes']} mins\n'
                    'Priority: ${_prediction!['priority_recommendation']}\n'
                    'Baseline: ${_prediction!['baseline_eta_minutes']} mins',
                    style: const TextStyle(color: Color(0xFF06B6D4), fontWeight: FontWeight.w600),
                  ),
                ],
              ],
            ),
          ),
        ),
      ],
    );
  }
}
