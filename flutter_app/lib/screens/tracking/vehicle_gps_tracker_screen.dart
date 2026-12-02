import 'dart:async';
import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';
import '../../services/api_service.dart';

class VehicleGpsTrackerScreen extends StatefulWidget {
  final int? initialTicketId;
  final String? initialTicketUuid;

  const VehicleGpsTrackerScreen({
    super.key,
    this.initialTicketId,
    this.initialTicketUuid,
  });

  @override
  State<VehicleGpsTrackerScreen> createState() => _VehicleGpsTrackerScreenState();
}

class _VehicleGpsTrackerScreenState extends State<VehicleGpsTrackerScreen> {
  final _ticketIdCtrl = TextEditingController();
  bool _isTracking = false;
  Timer? _timer;
  Position? _currentPosition;
  String _statusMessage = 'GPS Tracker idle. Tap start to begin transmission.';
  int _transmissionsCount = 0;
  DateTime? _lastTransmissionTime;
  bool _hasLocationPermission = false;
  int _intervalSeconds = 5;

  List<dynamic> _activeTickets = [];
  bool _loadingTickets = false;

  @override
  void initState() {
    super.initState();
    if (widget.initialTicketId != null) {
      _ticketIdCtrl.text = widget.initialTicketId.toString();
    }
    _checkPermissions();
    _fetchActiveTickets();
  }

  @override
  void dispose() {
    _timer?.cancel();
    _ticketIdCtrl.dispose();
    super.dispose();
  }

  Future<void> _checkPermissions() async {
    bool serviceEnabled = await Geolocator.isLocationServiceEnabled();
    if (!serviceEnabled) {
      setState(() => _statusMessage = 'Location services are disabled on this phone.');
      return;
    }

    LocationPermission permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
      if (permission == LocationPermission.denied) {
        setState(() => _statusMessage = 'Location permissions denied.');
        return;
      }
    }

    if (permission == LocationPermission.deniedForever) {
      setState(() => _statusMessage = 'Location permissions permanently denied. Enable in phone settings.');
      return;
    }

    setState(() {
      _hasLocationPermission = true;
      _statusMessage = 'GPS ready. Select a ticket and start tracking.';
    });
  }

  Future<void> _fetchActiveTickets() async {
    if (!ApiService.hasToken) {
      if (mounted) {
        setState(() => _statusMessage = 'Sign in as Valet Staff first, or enter a Ticket ID after signing in.');
      }
      return;
    }
    setState(() => _loadingTickets = true);
    try {
      final list = await ApiService.getTickets();
      if (mounted) {
        setState(() {
          _activeTickets = list.where((t) => t['status'] != 'completed').toList();
          if (_ticketIdCtrl.text.isEmpty && _activeTickets.isNotEmpty) {
            _ticketIdCtrl.text = _activeTickets.first['id'].toString();
          }
        });
      }
    } catch (_) {
      // If not logged in, user can type ticket ID manually
    } finally {
      if (mounted) setState(() => _loadingTickets = false);
    }
  }

  void _toggleTracking() {
    if (_isTracking) {
      _stopTracking();
    } else {
      _startTracking();
    }
  }

  Future<void> _startTracking() async {
    if (!ApiService.hasToken) {
      _snack('Please sign in as Valet Staff or Management first to transmit GPS.', isError: true);
      return;
    }
    final ticketId = int.tryParse(_ticketIdCtrl.text.trim());
    if (ticketId == null) {
      _snack('Please enter or select a valid Ticket ID', isError: true);
      return;
    }

    if (!_hasLocationPermission) {
      await _checkPermissions();
      if (!_hasLocationPermission) return;
    }

    setState(() {
      _isTracking = true;
      _statusMessage = 'Transmitting live vehicle coordinates...';
    });

    // Send immediately, then every interval
    await _captureAndSend(ticketId);
    _timer = Timer.periodic(Duration(seconds: _intervalSeconds), (_) {
      _captureAndSend(ticketId);
    });
  }

  void _stopTracking() {
    _timer?.cancel();
    _timer = null;
    setState(() {
      _isTracking = false;
      _statusMessage = 'GPS transmission stopped.';
    });
  }

  Future<void> _captureAndSend(int ticketId) async {
    try {
      final pos = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 5),
        ),
      );

      final speedKmh = pos.speed * 3.6; // convert m/s to km/h

      final res = await ApiService.logGpsLocation(
        ticketId: ticketId,
        latitude: pos.latitude,
        longitude: pos.longitude,
        speedKmh: speedKmh > 0 ? speedKmh : 0.0,
        heading: pos.heading,
        isSimulated: false,
      );

      final inside = res['is_in_geofence'] ?? true;

      if (mounted) {
        setState(() {
          _currentPosition = pos;
          _transmissionsCount++;
          _lastTransmissionTime = DateTime.now();
          _statusMessage = inside
              ? 'Transmitting OK • Within Authorized Geofence'
              : '⚠️ ALERT: Vehicle outside Geofence Perimeter!';
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _statusMessage = 'Transmission error: $e';
        });
      }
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

  @override
  Widget build(BuildContext context) {
    const cyan = Color(0xFF06B6D4);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Dedicated Vehicle GPS Tracker'),
        actions: [
          IconButton(
            tooltip: 'Refresh Active Tickets',
            icon: const Icon(Icons.refresh),
            onPressed: _loadingTickets ? null : _fetchActiveTickets,
          ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Status banner
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: _isTracking
                    ? (_statusMessage.contains('ALERT') ? Colors.red.withOpacity(0.2) : Colors.green.withOpacity(0.15))
                    : const Color(0xFF131C31),
                borderRadius: BorderRadius.circular(16),
                border: Border.all(
                  color: _isTracking
                      ? (_statusMessage.contains('ALERT') ? Colors.redAccent : Colors.greenAccent)
                      : Colors.white12,
                  width: 1.5,
                ),
              ),
              child: Row(
                children: [
                  Icon(
                    _isTracking ? Icons.satellite_alt : Icons.phone_android,
                    color: _isTracking ? Colors.greenAccent : cyan,
                    size: 32,
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          _isTracking ? 'TRACKER ACTIVE (VEHICLE MODE)' : 'STANDBY MODE',
                          style: TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.bold,
                            color: _isTracking ? Colors.greenAccent : Colors.white70,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          _statusMessage,
                          style: const TextStyle(fontSize: 12, color: Colors.white),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 18),

            // Target Ticket Card
            Card(
              child: Padding(
                padding: const EdgeInsets.all(18),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Vehicle Session Binding', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
                    const SizedBox(height: 8),
                    const Text(
                      'Place this phone inside the vehicle. The app transmits live GPS coordinates to the cloud backend.',
                      style: TextStyle(fontSize: 12, color: Colors.white70),
                    ),
                    const SizedBox(height: 14),
                    if (_activeTickets.isNotEmpty) ...[
                      DropdownButtonFormField<int>(
                        decoration: const InputDecoration(labelText: 'Select Active Valet Ticket'),
                        value: int.tryParse(_ticketIdCtrl.text),
                        items: _activeTickets.map((t) {
                          return DropdownMenuItem<int>(
                            value: t['id'] as int,
                            child: Text('${t['ticket_uuid']} (Slot: ${t['parking_slot_id'] ?? 'Pending'})'),
                          );
                        }).toList(),
                        onChanged: _isTracking
                            ? null
                            : (val) {
                                if (val != null) {
                                  setState(() => _ticketIdCtrl.text = val.toString());
                                }
                              },
                      ),
                      const SizedBox(height: 12),
                    ],
                    TextField(
                      controller: _ticketIdCtrl,
                      enabled: !_isTracking,
                      keyboardType: TextInputType.number,
                      decoration: const InputDecoration(
                        labelText: 'Ticket ID (Numeric)',
                        hintText: 'e.g. 1 or 2',
                        prefixIcon: Icon(Icons.confirmation_number_outlined),
                      ),
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        const Text('Update Frequency:', style: TextStyle(fontSize: 13)),
                        const Spacer(),
                        DropdownButton<int>(
                          value: _intervalSeconds,
                          dropdownColor: const Color(0xFF131C31),
                          items: const [
                            DropdownMenuItem(value: 3, child: Text('Every 3 sec (High-res)')),
                            DropdownMenuItem(value: 5, child: Text('Every 5 sec (Recommended)')),
                            DropdownMenuItem(value: 10, child: Text('Every 10 sec (Battery saver)')),
                          ],
                          onChanged: _isTracking ? null : (v) => setState(() => _intervalSeconds = v ?? 5),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 18),

            // Live Telemetry Readout
            Card(
              child: Padding(
                padding: const EdgeInsets.all(18),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Live Sensor Telemetry', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
                    const SizedBox(height: 14),
                    _telemetryRow('Latitude', _currentPosition?.latitude.toStringAsFixed(6) ?? '--'),
                    _telemetryRow('Longitude', _currentPosition?.longitude.toStringAsFixed(6) ?? '--'),
                    _telemetryRow(
                      'Speed',
                      _currentPosition != null
                          ? '${(_currentPosition!.speed * 3.6).toStringAsFixed(1)} km/h'
                          : '--',
                    ),
                    _telemetryRow('Heading', _currentPosition != null ? '${_currentPosition!.heading.toStringAsFixed(0)}°' : '--'),
                    _telemetryRow('Accuracy', _currentPosition != null ? '±${_currentPosition!.accuracy.toStringAsFixed(1)} m' : '--'),
                    _telemetryRow('Pings Sent', '$_transmissionsCount'),
                    _telemetryRow(
                      'Last Ping',
                      _lastTransmissionTime != null
                          ? '${_lastTransmissionTime!.hour.toString().padLeft(2, '0')}:${_lastTransmissionTime!.minute.toString().padLeft(2, '0')}:${_lastTransmissionTime!.second.toString().padLeft(2, '0')}'
                          : 'None',
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 24),

            // Action Button
            ElevatedButton.icon(
              style: ElevatedButton.styleFrom(
                backgroundColor: _isTracking ? Colors.redAccent : cyan,
                padding: const EdgeInsets.symmetric(vertical: 16),
              ),
              onPressed: _toggleTracking,
              icon: Icon(_isTracking ? Icons.stop_circle : Icons.play_circle_fill),
              label: Text(
                _isTracking ? 'STOP GPS TRANSMISSION' : 'START VEHICLE GPS TRANSMISSION',
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _telemetryRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: const TextStyle(color: Colors.white70, fontSize: 13)),
          Text(value, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
        ],
      ),
    );
  }
}
