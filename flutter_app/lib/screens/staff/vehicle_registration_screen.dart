import 'dart:io';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import '../../core/app_theme.dart';
import '../../services/api_service.dart';
import 'ticket_detail_sheet.dart';

class VehicleRegistrationScreen extends StatefulWidget {
  const VehicleRegistrationScreen({super.key});

  @override
  State<VehicleRegistrationScreen> createState() => _VehicleRegistrationScreenState();
}

class _VehicleRegistrationScreenState extends State<VehicleRegistrationScreen> {
  final _formKey = GlobalKey<FormState>();
  final _customerNameCtrl = TextEditingController();
  final _customerPhoneCtrl = TextEditingController();
  final _plateCtrl = TextEditingController();
  final _brandCtrl = TextEditingController();
  final _modelCtrl = TextEditingController();
  final _colorCtrl = TextEditingController();
  final _notesCtrl = TextEditingController();

  final ImagePicker _picker = ImagePicker();
  String _vehicleType = 'Sedan';

  // Angle -> Local file path captured from real camera (ENTRY Inspection)
  final Map<String, String> _capturedPhotos = {};
  final List<String> _extraDamagePhotos = [];
  static const List<Map<String, dynamic>> _photoAngles = [
    {'key': 'front', 'label': 'Front View', 'required': true},
    {'key': 'rear', 'label': 'Rear View', 'required': true},
    {'key': 'left', 'label': 'Left Side', 'required': true},
    {'key': 'right', 'label': 'Right Side', 'required': true},
    {'key': 'bonnet_windshield', 'label': 'Bonnet & Windshield', 'required': true},
    {'key': 'wheels_tyres', 'label': 'Wheels & Tyres', 'required': true},
    {'key': 'interior', 'label': 'Interior (Opt.)', 'required': false},
    {'key': 'damage', 'label': 'Close-Up (Opt.)', 'required': false},
  ];

  bool _loadingSlots = true;
  bool _submitting = false;
  String _submitStatus = '';
  List<dynamic> _zones = [];
  List<dynamic> _availableSlots = [];
  String _selectedZone = 'ALL';
  int? _selectedSlotId;

  @override
  void initState() {
    super.initState();
    _loadZonesAndSlots();
  }

  @override
  void dispose() {
    _customerNameCtrl.dispose();
    _customerPhoneCtrl.dispose();
    _plateCtrl.dispose();
    _brandCtrl.dispose();
    _modelCtrl.dispose();
    _colorCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadZonesAndSlots() async {
    setState(() => _loadingSlots = true);
    try {
      final results = await Future.wait([
        ApiService.getParkingZones(),
        ApiService.getParkingSlots(statusFilter: 'available'),
      ]);
      if (!mounted) return;
      setState(() {
        _zones = results[0];
        _availableSlots = results[1];
        if (_availableSlots.isNotEmpty && _selectedSlotId == null) {
          _selectedSlotId = _availableSlots.first['id'] as int;
        }
      });
    } catch (e) {
      _snack('Failed to load slots: $e', isError: true);
    } finally {
      if (mounted) setState(() => _loadingSlots = false);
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

  Future<void> _capturePhoto(String angleKey) async {
    try {
      final src = await pickPhotoSourceSheet(context, title: 'Capture BEFORE Photo ($angleKey)');
      if (src == null) return;
      final XFile? photo = await _picker.pickImage(
        source: src,
        imageQuality: 85,
        maxWidth: 1600,
      );
      if (photo != null && mounted) {
        setState(() => _capturedPhotos[angleKey] = photo.path);
      }
    } catch (e) {
      _snack('Photo error: $e. Ensure camera/storage permission is enabled.', isError: true);
    }
  }

  Future<void> _submitRegistration() async {
    if (!_formKey.currentState!.validate()) return;
    if (_selectedSlotId == null) {
      _snack('Please select an available parking slot.', isError: true);
      return;
    }
    if (_capturedPhotos.isEmpty) {
      _snack('Please capture at least 1 real camera vehicle photo.', isError: true);
      return;
    }

    setState(() {
      _submitting = true;
      _submitStatus = 'Registering vehicle & assigning slot...';
    });

    try {
      final ticket = await ApiService.registerVehicle(
        customerName: _customerNameCtrl.text.trim(),
        customerPhone: _customerPhoneCtrl.text.trim(),
        licensePlate: _plateCtrl.text.trim().toUpperCase(),
        brand: _brandCtrl.text.trim(),
        model: _modelCtrl.text.trim(),
        color: _colorCtrl.text.trim(),
        vehicleType: _vehicleType,
        slotId: _selectedSlotId!,
        notes: _notesCtrl.text.trim().isEmpty ? null : _notesCtrl.text.trim(),
      );

      final ticketId = ticket['id'] as int;
      int idx = 0;
      final qualityWarnings = <String>[];
      for (final entry in _capturedPhotos.entries) {
        idx++;
        if (mounted) {
          setState(() {
            _submitStatus = 'Uploading ENTRY ${entry.key} photo ($idx/${_capturedPhotos.length})...';
          });
        }
        final upRes = await ApiService.uploadInspectionPhoto(
          ticketId: ticketId,
          filePath: entry.value,
          angle: entry.key,
          phase: 'before_parking',
          inspectionType: 'ENTRY',
        );
        if (upRes['quality_warning'] != null) {
          qualityWarnings.add('${entry.key}: ${upRes['quality_warning']}');
        }
      }
      for (final extraPath in _extraDamagePhotos) {
        await ApiService.uploadInspectionPhoto(
          ticketId: ticketId,
          filePath: extraPath,
          angle: 'damage',
          phase: 'before_parking',
          inspectionType: 'ENTRY',
          damageNotes: 'Extra close-up captured at ENTRY check-in',
        );
      }

      if (qualityWarnings.isNotEmpty && mounted) {
        _snack('Saved ENTRY photos. Quality note: ${qualityWarnings.first}');
      }

      // Reload complete ticket with images before presenting delivery sheet
      final fullTicket = Map<String, dynamic>.from(
        await ApiService.get('/tickets/$ticketId'),
      );

      if (!mounted) return;
      setState(() {
        _submitting = false;
        _submitStatus = '';
      });

      await showTicketDetailSheet(context, fullTicket);
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        setState(() {
          _submitting = false;
          _submitStatus = '';
        });
        _snack(e.toString(), isError: true);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final filteredSlots = _selectedZone == 'ALL'
        ? _availableSlots
        : _availableSlots.where((s) => s['section'] == _selectedZone).toList();

    return Scaffold(
      appBar: AppBar(
        title: const Text('Register New Vehicle'),
        actions: [
          IconButton(
            tooltip: 'Reload Slots',
            onPressed: _loadZonesAndSlots,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Form(
        key: _formKey,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 36),
          children: [
            // Section 1: Customer Information
            _sectionHeader('1. Customer Details', Icons.person_outline_rounded),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  children: [
                    TextFormField(
                      controller: _customerNameCtrl,
                      decoration: const InputDecoration(
                        labelText: 'Customer Full Name *',
                        prefixIcon: Icon(Icons.person_rounded, size: 20),
                      ),
                      validator: (v) => (v == null || v.trim().length < 2) ? 'Enter customer name' : null,
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _customerPhoneCtrl,
                      keyboardType: TextInputType.phone,
                      decoration: const InputDecoration(
                        labelText: 'Mobile Number (SMS / WhatsApp) *',
                        hintText: '+91 9876543210',
                        prefixIcon: Icon(Icons.phone_android_rounded, size: 20),
                      ),
                      validator: (v) => (v == null || v.trim().length < 6) ? 'Enter valid mobile number' : null,
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 18),

            // Section 2: Vehicle Information
            _sectionHeader('2. Vehicle Details', Icons.directions_car_filled_rounded),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  children: [
                    TextFormField(
                      controller: _plateCtrl,
                      textCapitalization: TextCapitalization.characters,
                      decoration: const InputDecoration(
                        labelText: 'Registration Number *',
                        hintText: 'UP16AX1234',
                        prefixIcon: Icon(Icons.confirmation_number_outlined, size: 20),
                      ),
                      validator: (v) => (v == null || v.trim().length < 3) ? 'Enter registration number' : null,
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: TextFormField(
                            controller: _brandCtrl,
                            decoration: const InputDecoration(labelText: 'Brand *', hintText: 'BMW'),
                            validator: (v) => (v == null || v.trim().isEmpty) ? 'Required' : null,
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: TextFormField(
                            controller: _modelCtrl,
                            decoration: const InputDecoration(labelText: 'Model *', hintText: '3 Series'),
                            validator: (v) => (v == null || v.trim().isEmpty) ? 'Required' : null,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: TextFormField(
                            controller: _colorCtrl,
                            decoration: const InputDecoration(labelText: 'Colour *', hintText: 'Blue'),
                            validator: (v) => (v == null || v.trim().length < 2) ? 'Required' : null,
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: DropdownButtonFormField<String>(
                            initialValue: _vehicleType,
                            dropdownColor: AppTheme.surfaceElevated,
                            decoration: const InputDecoration(labelText: 'Type'),
                            items: const [
                              DropdownMenuItem(value: 'Sedan', child: Text('Sedan')),
                              DropdownMenuItem(value: 'SUV', child: Text('SUV')),
                              DropdownMenuItem(value: 'Luxury', child: Text('Luxury')),
                              DropdownMenuItem(value: 'Electric', child: Text('Electric')),
                              DropdownMenuItem(value: 'Sports', child: Text('Sports')),
                            ],
                            onChanged: (v) => setState(() => _vehicleType = v ?? 'Sedan'),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _notesCtrl,
                      decoration: const InputDecoration(
                        labelText: 'Valet Remarks (Optional)',
                        prefixIcon: Icon(Icons.notes_outlined, size: 20),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 18),

            // Section 3: Real Camera Multi-Photo Capture
            _sectionHeader(
              '3. Camera Inspection (${_capturedPhotos.length} captured)',
              Icons.camera_alt_rounded,
            ),
            const Text(
              'Tap each angle below to launch the device camera. Retake or remove before submitting.',
              style: TextStyle(fontSize: 12, color: AppTheme.textMuted),
            ),
            const SizedBox(height: 10),
            GridView.builder(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                crossAxisCount: 2,
                childAspectRatio: 1.08,
                crossAxisSpacing: 10,
                mainAxisSpacing: 10,
              ),
              itemCount: _photoAngles.length,
              itemBuilder: (ctx, i) {
                final item = _photoAngles[i];
                final key = item['key'] as String;
                final label = item['label'] as String;
                final path = _capturedPhotos[key];

                return Container(
                  decoration: BoxDecoration(
                    color: AppTheme.surfaceCard,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(
                      color: path != null ? AppTheme.emeraldGreen : AppTheme.borderNavy,
                      width: path != null ? 1.5 : 1,
                    ),
                  ),
                  clipBehavior: Clip.antiAlias,
                  child: path != null
                      ? Stack(
                          fit: StackFit.expand,
                          children: [
                            Image.file(File(path), fit: BoxFit.cover),
                            Container(color: Colors.black.withValues(alpha: 0.25)),
                            Positioned(
                              top: 6,
                              left: 8,
                              child: Container(
                                padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
                                decoration: BoxDecoration(
                                  color: AppTheme.bgCanvas.withValues(alpha: 0.85),
                                  borderRadius: BorderRadius.circular(8),
                                ),
                                child: Text(
                                  label,
                                  style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w700),
                                ),
                              ),
                            ),
                            Positioned(
                              bottom: 6,
                              left: 6,
                              right: 6,
                              child: Row(
                                children: [
                                  Expanded(
                                    child: InkWell(
                                      onTap: () => _capturePhoto(key),
                                      child: Container(
                                        padding: const EdgeInsets.symmetric(vertical: 5),
                                        decoration: BoxDecoration(
                                          color: AppTheme.electricBlue,
                                          borderRadius: BorderRadius.circular(8),
                                        ),
                                        alignment: Alignment.center,
                                        child: const Text(
                                          'Retake',
                                          style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700),
                                        ),
                                      ),
                                    ),
                                  ),
                                  const SizedBox(width: 6),
                                  InkWell(
                                    onTap: () => setState(() => _capturedPhotos.remove(key)),
                                    child: Container(
                                      padding: const EdgeInsets.all(5),
                                      decoration: BoxDecoration(
                                        color: AppTheme.alertCoral,
                                        borderRadius: BorderRadius.circular(8),
                                      ),
                                      child: const Icon(Icons.delete_outline, size: 16, color: Colors.white),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        )
                      : InkWell(
                          onTap: () => _capturePhoto(key),
                          child: Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Container(
                                padding: const EdgeInsets.all(12),
                                decoration: const BoxDecoration(
                                  color: AppTheme.softBlueTint,
                                  shape: BoxShape.circle,
                                ),
                                child: const Icon(Icons.photo_camera_rounded, color: AppTheme.skyBlue, size: 26),
                              ),
                              const SizedBox(height: 8),
                              Text(
                                label,
                                style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700),
                              ),
                              const Text(
                                'Tap to capture',
                                style: TextStyle(fontSize: 11, color: AppTheme.textMuted),
                              ),
                            ],
                          ),
                        ),
                );
              },
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                OutlinedButton.icon(
                  onPressed: () async {
                    final src = await pickPhotoSourceSheet(context, title: 'Add Extra Close-Up Photo');
                    if (src == null) return;
                    final XFile? extra = await _picker.pickImage(source: src, imageQuality: 85, maxWidth: 1600);
                    if (extra != null && mounted) {
                      setState(() => _extraDamagePhotos.add(extra.path));
                    }
                  },
                  icon: const Icon(Icons.add_a_photo_outlined, size: 17),
                  label: Text('Add Extra Damage Photo (${_extraDamagePhotos.length})'),
                ),
                if (_extraDamagePhotos.isNotEmpty) ...[
                  const SizedBox(width: 8),
                  TextButton(
                    onPressed: () => setState(() => _extraDamagePhotos.clear()),
                    child: const Text('Clear Extra', style: TextStyle(color: AppTheme.alertCoral)),
                  ),
                ],
              ],
            ),
            const SizedBox(height: 16),

            // Section 4: Assign Zone, Floor & Slot
            _sectionHeader('4. Assign Parking Zone, Floor & Slot', Icons.grid_view_rounded),
            if (_loadingSlots)
              const Padding(
                padding: EdgeInsets.all(16),
                child: Center(child: CircularProgressIndicator()),
              )
            else ...[
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    Padding(
                      padding: const EdgeInsets.only(right: 8),
                      child: ChoiceChip(
                        label: const Text('All Zones'),
                        selected: _selectedZone == 'ALL',
                        onSelected: (_) => setState(() => _selectedZone = 'ALL'),
                      ),
                    ),
                    ..._zones.map((z) {
                      final code = (z['code'] ?? '').toString();
                      final floor = (z['floor_level'] ?? '').toString();
                      return Padding(
                        padding: const EdgeInsets.only(right: 8),
                        child: ChoiceChip(
                          label: Text('Zone $code ($floor)'),
                          selected: _selectedZone == code,
                          onSelected: (_) => setState(() => _selectedZone = code),
                        ),
                      );
                    }),
                  ],
                ),
              ),
              const SizedBox(height: 10),
              if (filteredSlots.isEmpty)
                const Card(
                  child: Padding(
                    padding: EdgeInsets.all(16),
                    child: Text('No available slots in this zone.', style: TextStyle(color: AppTheme.amberWarning)),
                  ),
                )
              else
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: filteredSlots.map((s) {
                    final id = s['id'] as int;
                    final selected = _selectedSlotId == id;
                    return InkWell(
                      onTap: () => setState(() => _selectedSlotId = id),
                      borderRadius: BorderRadius.circular(12),
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                        decoration: BoxDecoration(
                          color: selected
                              ? AppTheme.electricBlue
                              : AppTheme.cardBg(context),
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(
                            color: selected ? AppTheme.skyBlue : AppTheme.emeraldGreen.withValues(alpha: 0.4),
                          ),
                        ),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              (s['slot_number'] ?? '').toString(),
                              style: TextStyle(
                                fontWeight: FontWeight.w800,
                                fontSize: 13,
                                color: selected ? Colors.white : AppTheme.primaryText(context),
                              ),
                            ),
                            Text(
                              '${s['floor_level'] ?? ''} • ${s['slot_type'] ?? ''}',
                              style: TextStyle(
                                fontSize: 10,
                                color: selected ? Colors.white70 : AppTheme.mutedCol(context),
                              ),
                            ),
                          ],
                        ),
                      ),
                    );
                  }).toList(),
                ),
            ],
            const SizedBox(height: 24),

            ElevatedButton.icon(
              onPressed: _submitting ? null : _submitRegistration,
              style: ElevatedButton.styleFrom(
                padding: const EdgeInsets.symmetric(vertical: 17),
              ),
              icon: _submitting
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                    )
                  : const Icon(Icons.qr_code_2_rounded),
              label: Text(
                _submitting ? _submitStatus : 'Save Vehicle & Generate Digital Ticket',
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _sectionHeader(String title, IconData icon) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        children: [
          Icon(icon, size: 18, color: AppTheme.skyBlue),
          const SizedBox(width: 8),
          Text(
            title,
            style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: AppTheme.primaryText(context)),
          ),
        ],
      ),
    );
  }
}
