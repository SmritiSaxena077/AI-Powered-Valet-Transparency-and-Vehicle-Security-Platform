import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../providers/auth_provider.dart';
import '../../services/api_service.dart';
import '../tracking/live_map_screen.dart';

class StaffHomeScreen extends StatefulWidget {
  const StaffHomeScreen({super.key});

  @override
  State<StaffHomeScreen> createState() => _StaffHomeScreenState();
}

class _StaffHomeScreenState extends State<StaffHomeScreen> {
  int _tab = 0;
  bool _loading = true;
  List<dynamic> _tickets = [];
  List<dynamic> _queue = [];
  List<dynamic> _slots = [];
  List<dynamic> _devices = [];
  Map<String, dynamic> _parkingStats = {};

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  Future<void> _refresh() async {
    setState(() => _loading = true);
    try {
      final results = await Future.wait([
        ApiService.getTickets(),
        ApiService.getRetrievalQueue(),
        ApiService.getParkingSlots(),
        ApiService.getParkingStats(),
        ApiService.getGpsDevices(),
      ]);
      if (!mounted) return;
      setState(() {
        _tickets = results[0] as List<dynamic>;
        _queue = results[1] as List<dynamic>;
        _slots = results[2] as List<dynamic>;
        _parkingStats = results[3] as Map<String, dynamic>;
        _devices = results[4] as List<dynamic>;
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

  Future<void> _assignAvailableSlot(int ticketId) async {
    final available = _slots.where((s) => s['status'] == 'available').toList();
    if (available.isEmpty) {
      _snack('No available parking slots!', isError: true);
      return;
    }
    final slot = available.first;
    try {
      await ApiService.assignSlot(ticketId, slot['id']);
      _snack('Assigned slot ${slot['slot_code']}');
      _refresh();
    } catch (e) {
      _snack(e.toString(), isError: true);
    }
  }

  Future<void> _updateTicketStatus(int ticketId, String status) async {
    try {
      await ApiService.updateTicketStatus(ticketId, status);
      _snack('Ticket updated to $status');
      _refresh();
    } catch (e) {
      _snack(e.toString(), isError: true);
    }
  }

  Future<void> _advanceRetrieval(int requestId, String newStatus) async {
    try {
      await ApiService.updateRetrievalStatus(requestId, newStatus);
      _snack('Retrieval marked $newStatus');
      _refresh();
    } catch (e) {
      _snack(e.toString(), isError: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final user = context.watch<AuthProvider>().user;

    return Scaffold(
      appBar: AppBar(
        title: Text('Staff • ${user?.fullName ?? 'Valet'}'),
        actions: [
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
                _buildTicketsTab(),
                _buildQueueTab(),
                _buildSlotsTab(),
                _buildGpsDevicesTab(),
              ],
            ),
      bottomNavigationBar: NavigationBar(
        backgroundColor: const Color(0xFF0F172A),
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.confirmation_number_outlined), label: 'Tickets'),
          NavigationDestination(icon: Icon(Icons.queue), label: 'Queue'),
          NavigationDestination(icon: Icon(Icons.grid_view), label: 'Slots'),
          NavigationDestination(icon: Icon(Icons.gps_fixed), label: 'GPS Phones'),
        ],
      ),
    );
  }

  Widget _buildTicketsTab() {
    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: _tickets.length,
        itemBuilder: (ctx, i) {
          final t = _tickets[i];
          final status = t['status'] ?? '';
          return Card(
            margin: const EdgeInsets.only(bottom: 12),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(t['ticket_uuid'] ?? '', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
                      Chip(label: Text(status.toString().toUpperCase())),
                    ],
                  ),
                  Text('PIN: ${t['pin_code'] ?? '--'} • Fee: Rs.${t['fee'] ?? 0}'),
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 8,
                    children: [
                      OutlinedButton.icon(
                        icon: const Icon(Icons.map, size: 16),
                        label: const Text('Live Map'),
                        onPressed: () {
                          Navigator.push(
                            context,
                            MaterialPageRoute(
                              builder: (_) => LiveMapScreen(
                                ticketId: t['id'],
                                ticketUuid: t['ticket_uuid'] ?? '',
                              ),
                            ),
                          );
                        },
                      ),
                      if (status == 'requested')
                        ElevatedButton(
                          onPressed: () => _assignAvailableSlot(t['id']),
                          child: const Text('Assign Slot & Park'),
                        ),
                      if (status == 'parked')
                        OutlinedButton(
                          onPressed: () => _updateTicketStatus(t['id'], 'completed'),
                          child: const Text('Check Out'),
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

  Widget _buildQueueTab() {
    if (_queue.isEmpty) {
      return const Center(child: Text('Retrieval queue is empty.'));
    }
    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: _queue.length,
      itemBuilder: (ctx, i) {
        final q = _queue[i];
        final status = q['status'] ?? 'pending';
        return Card(
          margin: const EdgeInsets.only(bottom: 12),
          child: ListTile(
            leading: const Icon(Icons.timer, color: Color(0xFF06B6D4)),
            title: Text('Ticket #${q['ticket_id']} • Priority: ${q['priority_level'] ?? 'Normal'}'),
            subtitle: Text('AI ETA: ${q['predicted_eta_minutes'] ?? '--'} min • Status: $status'),
            trailing: status == 'pending'
                ? ElevatedButton(
                    onPressed: () => _advanceRetrieval(q['id'], 'dispatched'),
                    child: const Text('Dispatch'),
                  )
                : status == 'dispatched'
                    ? ElevatedButton(
                        onPressed: () => _advanceRetrieval(q['id'], 'completed'),
                        child: const Text('Complete'),
                      )
                    : const Icon(Icons.check_circle, color: Colors.green),
          ),
        );
      },
    );
  }

  Widget _buildSlotsTab() {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Text(
              'Capacity: ${_parkingStats['total_slots'] ?? _slots.length} • '
              'Occupied: ${_parkingStats['occupied_slots'] ?? 0} • '
              'Occupancy: ${_parkingStats['occupancy_rate'] ?? 0}%',
              style: const TextStyle(fontWeight: FontWeight.w700),
            ),
          ),
        ),
        const SizedBox(height: 12),
        GridView.builder(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
            crossAxisCount: 3,
            childAspectRatio: 1.4,
            crossAxisSpacing: 8,
            mainAxisSpacing: 8,
          ),
          itemCount: _slots.length,
          itemBuilder: (ctx, i) {
            final s = _slots[i];
            final occ = s['status'] == 'occupied';
            return InkWell(
              onTap: () async {
                await ApiService.toggleSlotStatus(s['id']);
                _refresh();
              },
              child: Container(
                decoration: BoxDecoration(
                  color: occ ? Colors.red.withOpacity(0.2) : const Color(0xFF06B6D4).withOpacity(0.15),
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: occ ? Colors.redAccent : const Color(0xFF06B6D4)),
                ),
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Text(s['slot_code'] ?? '', style: const TextStyle(fontWeight: FontWeight.w700)),
                    Text(s['status'] ?? '', style: const TextStyle(fontSize: 11)),
                  ],
                ),
              ),
            );
          },
        ),
      ],
    );
  }

  Widget _buildGpsDevicesTab() {
    final activeTickets = _tickets.where((t) => t['status'] != 'completed').toList();
    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: _devices.length,
      itemBuilder: (ctx, i) {
        final d = _devices[i];
        final isAssigned = d['status'] == 'assigned';
        final assignedTicketId = d['assigned_ticket_id'];
        return Card(
          margin: const EdgeInsets.only(bottom: 12),
          child: ListTile(
            leading: Icon(
              Icons.phone_android,
              color: isAssigned ? const Color(0xFF06B6D4) : Colors.white54,
            ),
            title: Text('${d['device_id']} • ${d['device_name']}'),
            subtitle: Text(
              isAssigned
                  ? 'Assigned to Ticket #$assignedTicketId'
                  : 'Available in device pool',
            ),
            trailing: isAssigned
                ? Wrap(
                    spacing: 6,
                    children: [
                      IconButton(
                        tooltip: 'View on Live Google Map',
                        icon: const Icon(Icons.map, color: Color(0xFF06B6D4)),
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
                      OutlinedButton(
                        onPressed: () async {
                          await ApiService.logGpsLocation(
                            ticketId: assignedTicketId,
                            latitude: 27.4924,
                            longitude: 77.6737,
                            speedKmh: 15.0,
                            isSimulated: false,
                          );
                          _snack('Sent phone GPS ping for Ticket #$assignedTicketId');
                        },
                        child: const Text('Ping GPS'),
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
                            final tId = activeTickets.first['id'];
                            await ApiService.assignGpsDevice(d['device_id'], tId);
                            _snack('Assigned ${d['device_id']} to Ticket #$tId');
                            _refresh();
                          },
                    child: const Text('Pair'),
                  ),
          ),
        );
      },
    );
  }
}
