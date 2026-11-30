import 'package:flutter/material.dart';
import '../../core/app_theme.dart';
import '../../services/api_service.dart';

class BookValetScreen extends StatefulWidget {
  const BookValetScreen({super.key});

  @override
  State<BookValetScreen> createState() => _BookValetScreenState();
}

class _BookValetScreenState extends State<BookValetScreen> {
  String _pickupLocation = 'Grand Horizon Hotel Portico';
  String _dropLocation = 'Subterranean Parking Bay B1';
  String _selectedTime = 'Today, 10:30 AM';
  String _selectedVehiclePlate = 'UP16AX1234';
  String _selectedVehicleModel = 'BMW 3 Series';
  double _durationHours = 2.5;
  bool _loading = false;

  final List<Map<String, String>> _vehicles = [
    {'plate': 'UP16AX1234', 'model': 'BMW 3 Series (M340i)'},
    {'plate': 'DL8CA5678', 'model': 'Audi A4 Premium'},
  ];

  Future<void> _confirmBooking() async {
    setState(() => _loading = true);
    try {
      final res = await ApiService.createTicket({
        'vehicle_plate': _selectedVehiclePlate,
        'vehicle_model': _selectedVehicleModel,
        'hotel_name': _pickupLocation,
        'duration_hours': _durationHours,
        'hourly_rate': 30.0,
        'payment_method': 'upi',
      });

      if (!mounted) return;
      showDialog(
        context: context,
        builder: (ctx) => AlertDialog(
          backgroundColor: Colors.white,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
          title: const Row(
            children: [
              Icon(Icons.check_circle, color: AppTheme.emeraldGreen),
              SizedBox(width: 8),
              Text('Booking Confirmed!', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 18)),
            ],
          ),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Ticket UUID: ${res['ticket_uuid']}'),
              const SizedBox(height: 6),
              Text('PIN: ${res['pin_code']}'),
              const SizedBox(height: 6),
              Text('Valet Fee: Rs.${res['fee']}'),
              const SizedBox(height: 12),
              const Text(
                'A valet attendant is assigned. You can track custody handover in real-time.',
                style: TextStyle(fontSize: 12, color: AppTheme.textMuted),
              ),
            ],
          ),
          actions: [
            ElevatedButton(
              style: ElevatedButton.styleFrom(backgroundColor: AppTheme.darkNavy),
              onPressed: () {
                Navigator.pop(ctx);
                Navigator.pop(context, true);
              },
              child: const Text('View Ticket'),
            ),
          ],
        ),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.toString()), backgroundColor: AppTheme.alertCoral),
      );
    } finally {
      if (mounted) setState(() => _loading = false);
    }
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
        title: const Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Book Valet',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: AppTheme.darkNavy),
            ),
            Text(
              'Schedule a trusted valet service',
              style: TextStyle(fontSize: 12, color: AppTheme.textMuted),
            ),
          ],
        ),
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // 1. Pickup Location Card
            _buildSelectionCard(
              icon: Icons.location_on_rounded,
              iconColor: AppTheme.electricBlue,
              title: 'Pickup Location',
              subtitle: _pickupLocation,
              onTap: () {},
            ),
            const SizedBox(height: 14),

            // 2. Drop Location Card
            _buildSelectionCard(
              icon: Icons.near_me_rounded,
              iconColor: const Color(0xFF6366F1),
              title: 'Drop Location',
              subtitle: _dropLocation,
              onTap: () {},
            ),
            const SizedBox(height: 14),

            // 3. Time Selection Card
            _buildSelectionCard(
              icon: Icons.calendar_month_rounded,
              iconColor: const Color(0xFF0284C7),
              title: 'Select Time',
              subtitle: _selectedTime,
              onTap: () {},
            ),
            const SizedBox(height: 18),

            // 4. Vehicle Selection
            const Text(
              'Select Vehicle',
              style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: AppTheme.darkNavy),
            ),
            const SizedBox(height: 10),
            Container(
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: AppTheme.borderLight),
                boxShadow: AppTheme.cardShadow,
              ),
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
              child: DropdownButtonHideUnderline(
                child: DropdownButton<String>(
                  value: _selectedVehiclePlate,
                  isExpanded: true,
                  icon: const Icon(Icons.keyboard_arrow_down_rounded, color: AppTheme.darkNavy),
                  items: _vehicles.map((v) {
                    return DropdownMenuItem<String>(
                      value: v['plate'],
                      child: Row(
                        children: [
                          const Icon(Icons.directions_car_filled, color: AppTheme.electricBlue, size: 20),
                          const SizedBox(width: 12),
                          Text('${v['model']} (${v['plate']})',
                              style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14)),
                        ],
                      ),
                    );
                  }).toList(),
                  onChanged: (val) {
                    if (val != null) {
                      setState(() {
                        _selectedVehiclePlate = val;
                        _selectedVehicleModel =
                            _vehicles.firstWhere((v) => v['plate'] == val)['model']!;
                      });
                    }
                  },
                ),
              ),
            ),
            const SizedBox(height: 20),

            // Duration Slider Card
            Card(
              child: Padding(
                padding: const EdgeInsets.all(18),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Text('Expected Stay', style: TextStyle(fontWeight: FontWeight.w700)),
                        Text('${_durationHours.toStringAsFixed(1)} hrs',
                            style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.electricBlue)),
                      ],
                    ),
                    Slider(
                      value: _durationHours,
                      min: 1,
                      max: 8,
                      divisions: 14,
                      activeColor: AppTheme.electricBlue,
                      onChanged: (v) => setState(() => _durationHours = v),
                    ),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Text('Rate: Rs.30/hr', style: TextStyle(fontSize: 12, color: AppTheme.textMuted)),
                        Text('Estimated Fee: Rs.${(_durationHours * 30).toStringAsFixed(0)}',
                            style: const TextStyle(fontWeight: FontWeight.w700, color: AppTheme.darkNavy)),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 24),

            // Confirm Button
            ElevatedButton(
              onPressed: _loading ? null : _confirmBooking,
              child: _loading
                  ? const SizedBox(
                      height: 22,
                      width: 22,
                      child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2),
                    )
                  : const Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Text('Confirm Booking', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                        SizedBox(width: 8),
                        Icon(Icons.arrow_forward_rounded, size: 18),
                      ],
                    ),
            ),
            const SizedBox(height: 24),

            // Valet Character Footer Card
            Container(
              height: 110,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(20),
                image: const DecorationImage(
                  image: AssetImage('assets/images/smart-garage.jpg'),
                  fit: BoxFit.cover,
                ),
                boxShadow: AppTheme.cardShadow,
              ),
              child: Container(
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(20),
                  gradient: LinearGradient(
                    colors: [
                      AppTheme.darkNavy.withValues(alpha: 0.8),
                      Colors.transparent,
                    ],
                  ),
                ),
                padding: const EdgeInsets.all(16),
                alignment: Alignment.centerLeft,
                child: const Text(
                  'Verified Valet Attendants\n100% Inspected & GPS Monitored',
                  style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.bold,
                    fontSize: 13,
                    height: 1.3,
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSelectionCard({
    required IconData icon,
    required Color iconColor,
    required String title,
    required String subtitle,
    required VoidCallback onTap,
  }) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(16),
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
              child: Icon(icon, color: iconColor, size: 20),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: const TextStyle(fontSize: 12, color: AppTheme.textMuted)),
                  const SizedBox(height: 2),
                  Text(subtitle,
                      style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: AppTheme.darkNavy)),
                ],
              ),
            ),
            const Icon(Icons.arrow_forward_ios_rounded, size: 14, color: AppTheme.textMuted),
          ],
        ),
      ),
    );
  }
}
