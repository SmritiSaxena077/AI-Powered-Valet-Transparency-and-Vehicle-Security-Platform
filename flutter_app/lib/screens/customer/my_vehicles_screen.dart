import 'package:flutter/material.dart';
import '../../core/app_theme.dart';
import '../../services/api_service.dart';

class MyVehiclesScreen extends StatefulWidget {
  const MyVehiclesScreen({super.key});

  @override
  State<MyVehiclesScreen> createState() => _MyVehiclesScreenState();
}

class _MyVehiclesScreenState extends State<MyVehiclesScreen> {
  List<dynamic> _vehicles = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _fetchVehicles();
  }

  Future<void> _fetchVehicles() async {
    try {
      final list = await ApiService.getVehicles();
      if (mounted) setState(() => _vehicles = list);
    } catch (_) {}
    if (mounted) setState(() => _loading = false);
  }

  Future<void> _showAddVehicleDialog() async {
    final plate = TextEditingController();
    final model = TextEditingController();
    final make = TextEditingController();

    await showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        title: const Text('Add Vehicle', style: TextStyle(fontWeight: FontWeight.bold)),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(controller: plate, decoration: const InputDecoration(labelText: 'License Plate (e.g. UP16AX1234)')),
            const SizedBox(height: 10),
            TextField(controller: make, decoration: const InputDecoration(labelText: 'Make (e.g. BMW)')),
            const SizedBox(height: 10),
            TextField(controller: model, decoration: const InputDecoration(labelText: 'Model (e.g. 3 Series)')),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: AppTheme.darkNavy),
            onPressed: () async {
              try {
                await ApiService.createVehicle({
                  'license_plate': plate.text.trim().toUpperCase(),
                  'make': make.text.trim().isEmpty ? 'BMW' : make.text.trim(),
                  'model': model.text.trim().isEmpty ? '3 Series' : model.text.trim(),
                  'year': 2024,
                  'color': 'Alpine White',
                  'vehicle_type': 'Car',
                });
                if (ctx.mounted) Navigator.pop(ctx);
                _fetchVehicles();
              } catch (_) {}
            },
            child: const Text('Save'),
          ),
        ],
      ),
    );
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
        title: const Text(
          'My Vehicles',
          style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: AppTheme.darkNavy),
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.add, size: 24, color: AppTheme.darkNavy),
            onPressed: _showAddVehicleDialog,
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : SingleChildScrollView(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // Vehicle 1: BMW 3 Series (Active)
                  _buildVehicleCard(
                    model: 'BMW 3 Series',
                    plate: 'UP16AX1234',
                    isActive: true,
                    imageAsset: 'assets/images/hero-valet-car.jpg',
                  ),
                  const SizedBox(height: 18),

                  // Vehicle 2: Audi A4 (Inactive)
                  _buildVehicleCard(
                    model: 'Audi A4',
                    plate: 'DL8CA5678',
                    isActive: false,
                    imageAsset: 'assets/images/ai-scan-car.jpg',
                  ),

                  // Dynamically loaded backend vehicles
                  ..._vehicles.where((v) => v['license_plate'] != 'UP16AX1234' && v['license_plate'] != 'DL8CA5678').map((v) {
                    return Padding(
                      padding: const EdgeInsets.only(top: 18),
                      child: _buildVehicleCard(
                        model: '${v['make']} ${v['model']}',
                        plate: v['license_plate'] ?? '',
                        isActive: false,
                        imageAsset: 'assets/images/smart-garage.jpg',
                      ),
                    );
                  }),
                ],
              ),
            ),
    );
  }

  Widget _buildVehicleCard({
    required String model,
    required String plate,
    required bool isActive,
    required String imageAsset,
  }) {
    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(22),
        border: Border.all(color: AppTheme.borderLight),
        boxShadow: AppTheme.cardShadow,
      ),
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Header with Active / Inactive Badge
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    model,
                    style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: AppTheme.darkNavy),
                  ),
                  const SizedBox(height: 2),
                  Text(plate, style: const TextStyle(fontSize: 12, color: AppTheme.textMuted)),
                ],
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: isActive ? AppTheme.emeraldGreen : const Color(0xFF94A3B8),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  isActive ? 'Active' : 'Inactive',
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 11,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),

          // Car Image
          Container(
            height: 150,
            width: double.infinity,
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(16),
              image: DecorationImage(
                image: AssetImage(imageAsset),
                fit: BoxFit.cover,
              ),
            ),
          ),
          const SizedBox(height: 16),

          // Action Buttons
          Row(
            children: [
              Expanded(
                child: OutlinedButton(
                  style: OutlinedButton.styleFrom(
                    foregroundColor: AppTheme.darkNavy,
                    side: const BorderSide(color: AppTheme.borderLight),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                    padding: const EdgeInsets.symmetric(vertical: 12),
                  ),
                  onPressed: () {},
                  child: const Text('View Details', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: OutlinedButton(
                  style: OutlinedButton.styleFrom(
                    foregroundColor: AppTheme.electricBlue,
                    side: const BorderSide(color: Color(0xFFBFDBFE)),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                    padding: const EdgeInsets.symmetric(vertical: 12),
                  ),
                  onPressed: _showAddVehicleDialog,
                  child: const Text('Add Vehicle', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
