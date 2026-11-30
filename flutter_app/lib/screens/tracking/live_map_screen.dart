import 'dart:async';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import '../../services/api_service.dart';
import 'vehicle_gps_tracker_screen.dart';

class LiveMapScreen extends StatefulWidget {
  final int ticketId;
  final String ticketUuid;
  final String? vehiclePlate;

  const LiveMapScreen({
    super.key,
    required this.ticketId,
    required this.ticketUuid,
    this.vehiclePlate,
  });

  @override
  State<LiveMapScreen> createState() => _LiveMapScreenState();
}

class _LiveMapScreenState extends State<LiveMapScreen> {
  GoogleMapController? _mapController;
  Timer? _pollTimer;

  bool _loading = true;
  bool _followVehicle = true;
  MapType _currentMapType = MapType.normal;

  // Real-time Vehicle State
  double _vehicleLat = 27.4924;
  double _vehicleLng = 77.6737;
  double _speedKmh = 0.0;
  double _heading = 0.0;
  bool _insideGeofence = true;
  String _sourceDevice = 'Awaiting Signal';
  String _lastUpdate = 'None';
  bool _isSimulated = false;

  // Venue Geofence Center & Radius
  double _geofenceCenterLat = 27.4924;
  double _geofenceCenterLng = 77.6737;
  double _geofenceRadiusMeters = 500.0;

  // Breadcrumb Route Trajectory
  final List<LatLng> _routeTrail = [];
  double _totalDistanceMeters = 0.0;
  double _distanceToHubMeters = 0.0;

  Set<Marker> _markers = {};
  Set<Circle> _circles = {};
  Set<Polyline> _polylines = {};

  @override
  void initState() {
    super.initState();
    _initData();
    _pollTimer = Timer.periodic(const Duration(seconds: 3), (_) => _fetchLatestGps());
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _mapController?.dispose();
    super.dispose();
  }

  double _haversineMeters(double lat1, double lon1, double lat2, double lon2) {
    const p = 0.017453292519943295; // pi / 180
    final a = 0.5 -
        math.cos((lat2 - lat1) * p) / 2 +
        math.cos(lat1 * p) * math.cos(lat2 * p) * (1 - math.cos((lon2 - lon1) * p)) / 2;
    return 12742000 * math.asin(math.sqrt(a));
  }

  String _cardinalDirection(double deg) {
    const directions = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
    final idx = ((deg % 360) / 45).round() % 8;
    return directions[idx];
  }

  Future<void> _initData() async {
    setState(() => _loading = true);
    try {
      final geofence = await ApiService.getGeofence();
      if (geofence['center'] != null) {
        _geofenceCenterLat = (geofence['center']['latitude'] as num).toDouble();
        _geofenceCenterLng = (geofence['center']['longitude'] as num).toDouble();
      }
      if (geofence['radius_meters'] != null) {
        _geofenceRadiusMeters = (geofence['radius_meters'] as num).toDouble();
      }
    } catch (_) {}

    // Load initial GPS history trail
    try {
      final history = await ApiService.getTrackingHistory(widget.ticketId, limit: 100);
      final chronological = history.reversed.toList();
      _routeTrail.clear();
      _totalDistanceMeters = 0.0;

      for (int i = 0; i < chronological.length; i++) {
        final pt = chronological[i];
        final lat = (pt['latitude'] as num).toDouble();
        final lng = (pt['longitude'] as num).toDouble();
        final currentPoint = LatLng(lat, lng);
        _routeTrail.add(currentPoint);

        if (i > 0) {
          final prevPoint = _routeTrail[i - 1];
          _totalDistanceMeters += _haversineMeters(
            prevPoint.latitude,
            prevPoint.longitude,
            currentPoint.latitude,
            currentPoint.longitude,
          );
        }
      }
    } catch (_) {}

    await _fetchLatestGps();
    if (mounted) setState(() => _loading = false);
  }

  Future<void> _fetchLatestGps() async {
    try {
      final res = await ApiService.getLatestPhoneLocation(widget.ticketId);
      final latest = res['latest'];
      final dev = res['device_id'] ?? 'Dedicated Phone';

      if (latest != null) {
        final lat = (latest['latitude'] as num).toDouble();
        final lng = (latest['longitude'] as num).toDouble();
        final spd = (latest['speed_kmh'] as num?)?.toDouble() ?? 0.0;
        final hdg = (latest['heading'] as num?)?.toDouble() ?? 0.0;
        final inGeo = latest['is_in_geofence'] == true;
        final isSim = latest['is_simulated'] == true;
        final timeStr = latest['recorded_at'] ?? 'Just now';

        final newPoint = LatLng(lat, lng);

        // Append to route trail if moved > 1.5 meters
        if (_routeTrail.isEmpty) {
          _routeTrail.add(newPoint);
        } else {
          final last = _routeTrail.last;
          final d = _haversineMeters(last.latitude, last.longitude, lat, lng);
          if (d > 1.5) {
            _routeTrail.add(newPoint);
            _totalDistanceMeters += d;
          }
        }

        final distHub = _haversineMeters(lat, lng, _geofenceCenterLat, _geofenceCenterLng);

        if (mounted) {
          setState(() {
            _vehicleLat = lat;
            _vehicleLng = lng;
            _speedKmh = spd;
            _heading = hdg;
            _insideGeofence = inGeo;
            _sourceDevice = dev;
            _isSimulated = isSim;
            _lastUpdate = timeStr;
            _distanceToHubMeters = distHub;
            _updateMapElements();
          });
        }
      } else {
        if (mounted) {
          setState(() {
            _sourceDevice = '$dev (Awaiting first GPS ping)';
            _updateMapElements();
          });
        }
      }
    } catch (_) {
      // Periodic background poll failure handled gracefully
    }
  }

  void _updateMapElements() {
    final vehiclePos = LatLng(_vehicleLat, _vehicleLng);
    final geofenceCenter = LatLng(_geofenceCenterLat, _geofenceCenterLng);

    final markers = <Marker>{};

    // 1. Hotel Valet Hub Base
    markers.add(
      Marker(
        markerId: const MarkerId('hotel_base'),
        position: geofenceCenter,
        icon: BitmapDescriptor.defaultMarkerWithHue(BitmapDescriptor.hueAzure),
        infoWindow: const InfoWindow(
          title: 'Hotel Valet Hub',
          snippet: 'Authorized Geofence Perimeter Center',
        ),
      ),
    );

    // 2. Start / Origin Marker (if trail has multiple points)
    if (_routeTrail.length > 1) {
      markers.add(
        Marker(
          markerId: const MarkerId('origin_start'),
          position: _routeTrail.first,
          icon: BitmapDescriptor.defaultMarkerWithHue(BitmapDescriptor.hueGreen),
          infoWindow: const InfoWindow(
            title: 'Custody Start Point',
            snippet: 'Initial check-in location',
          ),
        ),
      );
    }

    // 3. Current Live Vehicle Position Marker
    markers.add(
      Marker(
        markerId: const MarkerId('vehicle_location'),
        position: vehiclePos,
        rotation: _heading,
        flat: true,
        anchor: const Offset(0.5, 0.5),
        icon: BitmapDescriptor.defaultMarkerWithHue(
          _insideGeofence ? BitmapDescriptor.hueCyan : BitmapDescriptor.hueRed,
        ),
        infoWindow: InfoWindow(
          title: widget.vehiclePlate ?? widget.ticketUuid,
          snippet: 'Speed: ${_speedKmh.toStringAsFixed(1)} km/h • ${_cardinalDirection(_heading)}',
        ),
      ),
    );

    // Geofence boundary circle
    final circles = <Circle>{
      Circle(
        circleId: const CircleId('geofence_perimeter'),
        center: geofenceCenter,
        radius: _geofenceRadiusMeters,
        strokeWidth: 2,
        strokeColor: const Color(0xFF06B6D4),
        fillColor: const Color(0xFF06B6D4).withValues(alpha: 0.12),
      ),
    };

    // Real-time movement trail polyline
    final polylines = <Polyline>{};
    if (_routeTrail.length > 1) {
      polylines.add(
        Polyline(
          polylineId: const PolylineId('vehicle_movement_trail'),
          points: List<LatLng>.from(_routeTrail),
          color: _insideGeofence ? const Color(0xFF06B6D4) : Colors.redAccent,
          width: 5,
          startCap: Cap.roundCap,
          endCap: Cap.roundCap,
          jointType: JointType.round,
        ),
      );
    }

    _markers = markers;
    _circles = circles;
    _polylines = polylines;

    if (_followVehicle) {
      _mapController?.animateCamera(
        CameraUpdate.newLatLng(vehiclePos),
      );
    }
  }

  Future<void> _triggerSimulation(String scenario) async {
    try {
      final res = await ApiService.simulateTracking(widget.ticketId, scenario);
      final status = res['geofence_status'] ?? scenario.toUpperCase();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('GPS Simulation ($scenario): $status'),
          backgroundColor: scenario == 'joyride' ? Colors.redAccent : const Color(0xFF06B6D4),
        ),
      );
      await _fetchLatestGps();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.toString()), backgroundColor: Colors.redAccent),
      );
    }
  }

  String _movementStateText() {
    if (_speedKmh > 10.0) return 'Cruising';
    if (_speedKmh > 1.0) return 'Maneuvering';
    return 'Parked / Stationary';
  }

  @override
  Widget build(BuildContext context) {
    const bgNavy = Color(0xFF0B1120);
    const cyan = Color(0xFF06B6D4);

    return Scaffold(
      appBar: AppBar(
        title: Text('Live Vehicle Radar • ${widget.ticketUuid}'),
        actions: [
          IconButton(
            tooltip: 'Toggle Satellite / Road Map',
            icon: Icon(_currentMapType == MapType.normal ? Icons.satellite : Icons.map),
            onPressed: () {
              setState(() {
                _currentMapType = _currentMapType == MapType.normal ? MapType.hybrid : MapType.normal;
              });
            },
          ),
          IconButton(
            tooltip: 'Turn phone into GPS Tracker',
            icon: const Icon(Icons.phonelink_ring),
            onPressed: () {
              Navigator.push(
                context,
                MaterialPageRoute(
                  builder: (_) => VehicleGpsTrackerScreen(
                    initialTicketId: widget.ticketId,
                    initialTicketUuid: widget.ticketUuid,
                  ),
                ),
              );
            },
          ),
          IconButton(
            tooltip: 'Refresh',
            icon: const Icon(Icons.refresh),
            onPressed: _fetchLatestGps,
          ),
        ],
      ),
      body: Stack(
        children: [
          // 1. Google Map View with Real-time Polyline Trail
          _loading
              ? const Center(child: CircularProgressIndicator())
              : GoogleMap(
                  mapType: _currentMapType,
                  initialCameraPosition: CameraPosition(
                    target: LatLng(_vehicleLat, _vehicleLng),
                    zoom: 16.5,
                  ),
                  onMapCreated: (ctrl) {
                    _mapController = ctrl;
                    _updateMapElements();
                  },
                  markers: _markers,
                  circles: _circles,
                  polylines: _polylines,
                  myLocationEnabled: false,
                  compassEnabled: true,
                  zoomControlsEnabled: false,
                ),

          // 2. Top Telemetry Card & Movement Sentry HUD
          Positioned(
            top: 14,
            left: 14,
            right: 14,
            child: Card(
              color: bgNavy.withValues(alpha: 0.94),
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(16),
                side: BorderSide(
                  color: _insideGeofence ? cyan : Colors.redAccent,
                  width: 1.5,
                ),
              ),
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    // Status Header
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Row(
                          children: [
                            Container(
                              width: 10,
                              height: 10,
                              decoration: BoxDecoration(
                                shape: BoxShape.circle,
                                color: _insideGeofence ? Colors.greenAccent : Colors.redAccent,
                              ),
                            ),
                            const SizedBox(width: 8),
                            Text(
                              _insideGeofence ? 'SECURE • IN PERIMETER' : '⚠️ GEOFENCE BREACH DETECTED!',
                              style: TextStyle(
                                fontSize: 13,
                                fontWeight: FontWeight.bold,
                                color: _insideGeofence ? Colors.greenAccent : Colors.redAccent,
                              ),
                            ),
                          ],
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                          decoration: BoxDecoration(
                            color: cyan.withValues(alpha: 0.2),
                            borderRadius: BorderRadius.circular(20),
                          ),
                          child: Text(
                            '${_speedKmh.toStringAsFixed(1)} km/h',
                            style: const TextStyle(
                              color: cyan,
                              fontWeight: FontWeight.bold,
                              fontSize: 12,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const Divider(color: Colors.white12, height: 16),

                    // Multi-Point Movement Metrics Grid
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceAround,
                      children: [
                        _metricItem('Movement', _movementStateText(), Icons.speed),
                        _metricItem(
                          'Heading',
                          '${_heading.toStringAsFixed(0)}° ${_cardinalDirection(_heading)}',
                          Icons.navigation,
                        ),
                        _metricItem(
                          'Trail Dist',
                          _totalDistanceMeters >= 1000
                              ? '${(_totalDistanceMeters / 1000).toStringAsFixed(2)} km'
                              : '${_totalDistanceMeters.toStringAsFixed(0)} m',
                          Icons.timeline,
                        ),
                        _metricItem(
                          'Hub Dist',
                          '${_distanceToHubMeters.toStringAsFixed(0)} m',
                          Icons.near_me,
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          'Device: $_sourceDevice • ${_isSimulated ? "Simulated" : "Live Phone"}',
                          style: const TextStyle(fontSize: 11, color: Colors.white70),
                        ),
                        Text(
                          'Points: ${_routeTrail.length} • Ping: ${_lastUpdate.contains("T") ? _lastUpdate.split("T").last.split(".").first : _lastUpdate}',
                          style: const TextStyle(fontSize: 11, color: cyan),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ),

          // 3. Floating Follow-Vehicle Toggle Button
          Positioned(
            right: 16,
            bottom: 84,
            child: FloatingActionButton.small(
              backgroundColor: _followVehicle ? cyan : const Color(0xFF131C31),
              foregroundColor: _followVehicle ? Colors.black : Colors.white,
              tooltip: _followVehicle ? 'Camera Tracking Active' : 'Camera Free',
              onPressed: () {
                setState(() => _followVehicle = !_followVehicle);
                if (_followVehicle) {
                  _mapController?.animateCamera(
                    CameraUpdate.newLatLng(LatLng(_vehicleLat, _vehicleLng)),
                  );
                }
              },
              child: Icon(_followVehicle ? Icons.gps_fixed : Icons.gps_not_fixed),
            ),
          ),

          // 4. Bottom Simulation & Action Controls
          Positioned(
            bottom: 18,
            left: 14,
            right: 14,
            child: Row(
              children: [
                Expanded(
                  child: ElevatedButton.icon(
                    style: ElevatedButton.styleFrom(
                      backgroundColor: Colors.redAccent.withValues(alpha: 0.9),
                      foregroundColor: Colors.white,
                      padding: const EdgeInsets.symmetric(vertical: 12),
                    ),
                    onPressed: () => _triggerSimulation('joyride'),
                    icon: const Icon(Icons.warning_amber_rounded, size: 16),
                    label: const Text('Simulate Joyride', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: ElevatedButton.icon(
                    style: ElevatedButton.styleFrom(
                      backgroundColor: cyan,
                      foregroundColor: Colors.black,
                      padding: const EdgeInsets.symmetric(vertical: 12),
                    ),
                    onPressed: () => _triggerSimulation('normal'),
                    icon: const Icon(Icons.check_circle_outline, size: 16),
                    label: const Text('Simulate Parking', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _metricItem(String label, String value, IconData icon) {
    return Column(
      children: [
        Icon(icon, size: 16, color: const Color(0xFF06B6D4)),
        const SizedBox(height: 2),
        Text(value, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
        Text(label, style: const TextStyle(color: Colors.white60, fontSize: 10)),
      ],
    );
  }
}
