import 'dart:async';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';
import '../../core/app_theme.dart';
import '../../services/api_service.dart';

class VehicleGpsTrackerScreen extends StatefulWidget {
  final int? initialTicketId;
  const VehicleGpsTrackerScreen({super.key, this.initialTicketId});

  @override
  State<VehicleGpsTrackerScreen> createState() => _VehicleGpsTrackerScreenState();
}

class _VehicleGpsTrackerScreenState extends State<VehicleGpsTrackerScreen> {
  StreamSubscription<Position>? _posSub;
  bool _starting = false;
  bool _isTracking = false;
  bool _hasConfirmedTransmission = false;
  bool _insideGeofence = true;
  bool _hasLocationPermission = false;
  bool _loadingTickets = false;

  int _intervalSeconds = 5;
  int _transmissionsCount = 0;
  DateTime? _lastTransmissionTime;
  DateTime? _lastSentAttempt;
  Position? _currentPosition;

  String _connectionState = 'DISCONNECTED'; // DISCONNECTED, CONNECTING, CONNECTED, ERROR
  String _statusMessage = 'Standby. Select an active parked vehicle and tap Start GPS.';
  String? _lastError;

  List<dynamic> _activeTickets = [];
  Map<String, dynamic>? _selectedTicket;

  @override
  void initState() {
    super.initState();
    _checkPermissions();
    _fetchActiveTickets();
  }

  @override
  void dispose() {
    _posSub?.cancel();
    super.dispose();
  }

  Future<void> _fetchActiveTickets() async {
    setState(() => _loadingTickets = true);
    try {
      final list = await ApiService.getTickets(activeOnly: true);
      final valid = list.where((raw) {
        final t = raw as Map<String, dynamic>;
        return t['status'] != 'completed' && t['vehicle_id'] != null;
      }).toList();

      if (mounted) {
        setState(() {
          _activeTickets = valid;
          if (_selectedTicket == null && valid.isNotEmpty) {
            if (widget.initialTicketId != null) {
              _selectedTicket = valid.firstWhere(
                (t) => t['id'] == widget.initialTicketId,
                orElse: () => valid.first,
              ) as Map<String, dynamic>;
            } else {
              _selectedTicket = valid.first as Map<String, dynamic>;
            }
          } else if (_selectedTicket != null) {
            final curId = _selectedTicket!['id'];
            final match = valid.where((t) => t['id'] == curId).toList();
            _selectedTicket = match.isNotEmpty
                ? match.first as Map<String, dynamic>
                : (valid.isNotEmpty ? valid.first as Map<String, dynamic> : null);
          }
          _loadingTickets = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loadingTickets = false;
          _lastError = 'Failed to load active tickets: $e';
        });
      }
    }
  }

  Future<bool> _checkPermissions() async {
    final serviceEnabled = await Geolocator.isLocationServiceEnabled();
    if (!serviceEnabled) {
      if (mounted) {
        setState(() {
          _hasLocationPermission = false;
          _statusMessage = 'Device Location (GPS) is disabled. Please enable GPS in system settings.';
        });
      }
      return false;
    }

    var perm = await Geolocator.checkPermission();
    if (perm == LocationPermission.denied) {
      perm = await Geolocator.requestPermission();
    }
    if (perm == LocationPermission.deniedForever) {
      if (mounted) {
        setState(() {
          _hasLocationPermission = false;
          _statusMessage = 'Location permission permanently denied. Enable it in App Settings.';
        });
      }
      return false;
    }
    final granted = perm == LocationPermission.whileInUse || perm == LocationPermission.always;
    if (mounted) {
      setState(() => _hasLocationPermission = granted);
    }
    return granted;
  }

  Future<void> _startTracking() async {
    if (_selectedTicket == null) {
      _snack('Select a valid active vehicle ticket first.', isError: true);
      return;
    }
    final ticketId = _selectedTicket!['id'] as int?;
    final vehicleId = _selectedTicket!['vehicle_id'] as int?;
    if (ticketId == null || vehicleId == null) {
      _snack('Selected ticket has no valid vehicle binding.', isError: true);
      return;
    }

    setState(() {
      _starting = true;
      _lastError = null;
      _connectionState = 'CONNECTING';
      _statusMessage = 'Verifying GPS permissions and acquiring satellite fix...';
    });

    final okPerm = await _checkPermissions();
    if (!okPerm) {
      setState(() {
        _starting = false;
        _connectionState = 'ERROR';
        _isTracking = false;
      });
      return;
    }

    late final LocationSettings locSettings;
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
      locSettings = AndroidSettings(
        accuracy: LocationAccuracy.bestForNavigation,
        distanceFilter: 0,
        intervalDuration: Duration(seconds: _intervalSeconds),
        foregroundNotificationConfig: const ForegroundNotificationConfig(
          notificationText: 'Transmitting live vehicle coordinates to AI Valet Pro.',
          notificationTitle: 'AI Valet Pro GPS Beacon Running',
          enableWakeLock: true,
        ),
      );
    } else {
      locSettings = const LocationSettings(
        accuracy: LocationAccuracy.high,
        distanceFilter: 0,
      );
    }

    // Read immediate position first to validate real GPS provider before marking active
    try {
      final firstPos = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 10),
        ),
      );
      await _transmitPosition(ticketId, vehicleId, firstPos);
    } catch (e) {
      if (mounted) {
        setState(() {
          _starting = false;
          _isTracking = false;
          _hasConfirmedTransmission = false;
          _connectionState = 'ERROR';
          _lastError = 'Unable to acquire/transmit GPS fix: $e';
          _statusMessage = 'GPS start failed. Check location permissions and network.';
        });
      }
      return;
    }

    _posSub?.cancel();
    _posSub = Geolocator.getPositionStream(locationSettings: locSettings).listen(
      (pos) {
        final now = DateTime.now();
        if (_lastSentAttempt == null || now.difference(_lastSentAttempt!).inSeconds >= _intervalSeconds) {
          _transmitPosition(ticketId, vehicleId, pos);
        }
      },
      onError: (err) {
        if (mounted) {
          setState(() {
            _connectionState = 'ERROR';
            _lastError = 'Location stream error: $err';
            _statusMessage = 'GPS stream interrupted ($err).';
          });
        }
      },
    );

    if (mounted) {
      setState(() {
        _starting = false;
        _isTracking = true;
      });
    }
  }

  void _stopTracking() {
    _posSub?.cancel();
    _posSub = null;
    setState(() {
      _isTracking = false;
      _hasConfirmedTransmission = false;
      _connectionState = 'DISCONNECTED';
      _statusMessage = 'GPS transmission stopped by operator.';
    });
  }

  Future<void> _transmitPosition(int ticketId, int vehicleId, Position pos) async {
    _lastSentAttempt = DateTime.now();
    final speedKmh = (pos.speed * 3.6).clamp(0.0, 250.0);

    try {
      final res = await ApiService.logGpsLocation(
        ticketId: ticketId,
        vehicleId: vehicleId,
        latitude: pos.latitude,
        longitude: pos.longitude,
        speedKmh: speedKmh,
        heading: pos.heading.isNaN ? 0.0 : pos.heading,
        accuracyMeters: pos.accuracy,
        isSimulated: false,
      );

      final inside = res['is_in_geofence'] ?? true;
      if (!mounted) return;
      setState(() {
        _currentPosition = pos;
        _transmissionsCount++;
        _lastTransmissionTime = DateTime.now();
        _hasConfirmedTransmission = true;
        _insideGeofence = inside == true;
        _connectionState = 'CONNECTED';
        _lastError = null;
        _statusMessage = _insideGeofence
            ? 'Connected • Real GPS telemetry synced within authorized geofence.'
            : 'GEOFENCE BREACH ALERT • Vehicle moved outside authorized perimeter!';
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _connectionState = 'ERROR';
        _lastError = e.toString();
        _statusMessage = 'Transmission error: $e';
      });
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

  @override
  Widget build(BuildContext context) {
    final bool activeAndConnected = _isTracking && _hasConfirmedTransmission && _connectionState == 'CONNECTED';
    final Color statusColor = activeAndConnected
        ? (_insideGeofence ? AppTheme.emeraldGreen : AppTheme.alertCoral)
        : (_connectionState == 'ERROR' ? AppTheme.alertCoral : AppTheme.amberWarning);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Vehicle GPS Beacon'),
        actions: [
          IconButton(
            tooltip: 'Refresh Active Vehicles',
            icon: const Icon(Icons.refresh),
            onPressed: (_loadingTickets || _isTracking) ? null : _fetchActiveTickets,
          ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Honest Connection Status Card
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: statusColor.withValues(alpha: 0.14),
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: statusColor.withValues(alpha: 0.65), width: 1.5),
              ),
              child: Row(
                children: [
                  Icon(
                    activeAndConnected
                        ? Icons.satellite_alt_rounded
                        : (_connectionState == 'ERROR' ? Icons.error_outline_rounded : Icons.gps_not_fixed_rounded),
                    color: statusColor,
                    size: 32,
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          activeAndConnected
                              ? 'TRACKER ACTIVE ($_connectionState)'
                              : (_starting ? 'CONNECTING...' : 'STANDBY ($_connectionState)'),
                          style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w800, color: statusColor),
                        ),
                        const SizedBox(height: 4),
                        Text(_statusMessage, style: const TextStyle(fontSize: 12)),
                      ],
                    ),
                  ),
                ],
              ),
            ),

            if (_lastError != null) ...[
              const SizedBox(height: 10),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: AppTheme.alertCoral.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppTheme.alertCoral.withValues(alpha: 0.5)),
                ),
                child: Text(_lastError!, style: const TextStyle(fontSize: 12, color: AppTheme.alertCoral)),
              ),
            ],
            const SizedBox(height: 14),

            // Active Ticket & Vehicle Binding
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Active Vehicle Binding', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                    const SizedBox(height: 6),
                    Text(
                      'Place this Android device inside the vehicle. Real GPS coordinates are sent with both ticket_id and vehicle_id.',
                      style: TextStyle(fontSize: 12, color: AppTheme.mutedCol(context)),
                    ),
                    const SizedBox(height: 12),
                    if (_loadingTickets)
                      const Center(child: Padding(padding: EdgeInsets.all(12), child: CircularProgressIndicator()))
                    else if (_activeTickets.isEmpty)
                      Container(
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: AppTheme.elevatedBg(context),
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: const Text(
                          'No active parked vehicles available. Register a vehicle first to start GPS tracking.',
                          style: TextStyle(fontSize: 12.5),
                        ),
                      )
                    else
                      DropdownButtonFormField<int>(
                        isExpanded: true,
                        initialValue: _selectedTicket?['id'] as int?,
                        decoration: const InputDecoration(labelText: 'Select Active Vehicle / Ticket'),
                        items: _activeTickets.map((raw) {
                          final t = raw as Map<String, dynamic>;
                          final v = (t['vehicle'] as Map<String, dynamic>?) ?? {};
                          final s = (t['parking_slot'] as Map<String, dynamic>?) ?? {};
                          final plate = (v['license_plate'] ?? 'Vehicle #${t['vehicle_id']}').toString();
                          final slotNum = (s['slot_number'] ?? 'Unassigned').toString();
                          return DropdownMenuItem<int>(
                            value: t['id'] as int,
                            child: Text(
                              '$plate • ${t['ticket_uuid']} (Slot: $slotNum)',
                              overflow: TextOverflow.ellipsis,
                            ),
                          );
                        }).toList(),
                        onChanged: _isTracking
                            ? null
                            : (val) {
                                if (val == null) return;
                                final match = _activeTickets.firstWhere((t) => t['id'] == val) as Map<String, dynamic>;
                                setState(() => _selectedTicket = match);
                              },
                      ),
                    if (_selectedTicket != null) ...[
                      const SizedBox(height: 10),
                      Text(
                        'Bound IDs: ticket_id=${_selectedTicket!['id']} • vehicle_id=${_selectedTicket!['vehicle_id']}',
                        style: const TextStyle(fontSize: 11.5, color: AppTheme.skyBlue, fontWeight: FontWeight.w700),
                      ),
                    ],
                    const SizedBox(height: 12),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Text('Ping Interval:', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                        DropdownButton<int>(
                          value: _intervalSeconds,
                          items: const [
                            DropdownMenuItem(value: 3, child: Text('Every 3 sec')),
                            DropdownMenuItem(value: 5, child: Text('Every 5 sec')),
                            DropdownMenuItem(value: 10, child: Text('Every 10 sec')),
                          ],
                          onChanged: _isTracking
                              ? null
                              : (v) {
                                  if (v != null) setState(() => _intervalSeconds = v);
                                },
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 14),

            // Telemetry Metrics Card
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Live Device Telemetry', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                    const SizedBox(height: 12),
                    _metricRow('Permission', _hasLocationPermission ? 'Granted' : 'Required'),
                    _metricRow('Connection Status', _connectionState),
                    _metricRow(
                      'Latitude / Longitude',
                      _currentPosition == null
                          ? 'Awaiting fix...'
                          : '${_currentPosition!.latitude.toStringAsFixed(6)}, ${_currentPosition!.longitude.toStringAsFixed(6)}',
                    ),
                    _metricRow(
                      'Speed',
                      _currentPosition == null ? '—' : '${(_currentPosition!.speed * 3.6).toStringAsFixed(1)} km/h',
                    ),
                    _metricRow(
                      'Heading',
                      _currentPosition == null ? '—' : '${_currentPosition!.heading.toStringAsFixed(0)}°',
                    ),
                    _metricRow(
                      'GPS Accuracy',
                      _currentPosition == null ? '—' : '±${_currentPosition!.accuracy.toStringAsFixed(1)} m',
                    ),
                    _metricRow('Successful Pings', '$_transmissionsCount'),
                    _metricRow(
                      'Last Successful Ping',
                      _lastTransmissionTime == null
                          ? 'None yet'
                          : '${_lastTransmissionTime!.hour.toString().padLeft(2, '0')}:'
                              '${_lastTransmissionTime!.minute.toString().padLeft(2, '0')}:'
                              '${_lastTransmissionTime!.second.toString().padLeft(2, '0')}',
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 18),

            // Start / Stop GPS Button
            ElevatedButton.icon(
              style: ElevatedButton.styleFrom(
                backgroundColor: _isTracking ? AppTheme.alertCoral : AppTheme.emeraldGreen,
                padding: const EdgeInsets.symmetric(vertical: 16),
              ),
              onPressed: _starting
                  ? null
                  : (_isTracking ? _stopTracking : (_activeTickets.isEmpty ? null : _startTracking)),
              icon: Icon(_isTracking ? Icons.stop_circle_rounded : Icons.play_arrow_rounded),
              label: Text(
                _isTracking
                    ? 'Stop GPS Transmission'
                    : (_starting ? 'Connecting GPS...' : 'Start Real GPS Tracking'),
              ),
            ),
            if (!_hasLocationPermission) ...[
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: _checkPermissions,
                icon: const Icon(Icons.location_on_outlined),
                label: const Text('Grant Location Permission'),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _metricRow(String label, String val) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 5),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: TextStyle(fontSize: 12.5, color: AppTheme.mutedCol(context))),
          Flexible(
            child: Text(
              val,
              textAlign: TextAlign.end,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700),
            ),
          ),
        ],
      ),
    );
  }
}
