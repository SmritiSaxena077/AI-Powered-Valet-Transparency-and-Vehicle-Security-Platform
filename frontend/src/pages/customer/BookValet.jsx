import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { vehicleService, ticketService } from '../../services/api';
import {
  Car, MapPin, Clock, CreditCard, Shield, QrCode, Smartphone,
  Banknote, Zap, Navigation, CheckCircle2, AlertCircle, Sparkles, Building2,
  Calendar, Info
} from 'lucide-react';

const POPULAR_VENUES = [
  { name: 'The Taj Palace & Resort', address: '1 Sardar Patel Marg, Diplomatic Enclave', distance: '1.2 km away', icon: '🏨' },
  { name: 'JW Marriott Luxury Suites', address: 'Asset Area 4, Aerocity Hospitality Dist.', distance: '2.8 km away', icon: '🌟' },
  { name: 'Leela Ambience Convention Hotel', address: '1 CBD Maharaj Surajmal Road', distance: '4.1 km away', icon: '🏛️' },
  { name: 'Spice Route Fine Dining & Lounge', address: 'Janpath Lane, Connaught Place', distance: '850 m away', icon: '🍽️' },
  { name: 'Sky High Rooftop Bistro', address: 'Ansal Plaza Mall, Khel Gaon Marg', distance: '3.4 km away', icon: '🍸' },
];

const BookValet = () => {
  const navigate = useNavigate();
  const { user } = useAuth();

  // 1. Vehicle & User Information
  const [customerName, setCustomerName] = useState(user?.full_name || '');
  const [licensePlate, setLicensePlate] = useState('');
  const [vehicleModel, setVehicleModel] = useState('');
  const [vehicleType, setVehicleType] = useState('Sedan');
  const [registeredVehicles, setRegisteredVehicles] = useState([]);
  const [useRegisteredVehicle, setUseRegisteredVehicle] = useState(false);
  const [selectedVehicleId, setSelectedVehicleId] = useState(null);

  // 2. Hotel / Restaurant & Location
  const [selectedHotel, setSelectedHotel] = useState(POPULAR_VENUES[0].name);
  const [hotelAddress, setHotelAddress] = useState(POPULAR_VENUES[0].address);
  const [customHotel, setCustomHotel] = useState('');
  const [userLocation, setUserLocation] = useState(null);
  const [locating, setLocating] = useState(false);
  const [locationStatus, setLocationStatus] = useState('');

  // 3. Duration & Hourly Rate (30 Rs per hour)
  const HOURLY_RATE = 30; // ₹30 per hour
  const [durationHours, setDurationHours] = useState(2); // default 2 hours
  const [customHoursInput, setCustomHoursInput] = useState('');

  // 4. Payment at Entry Point
  const [paymentMethod, setPaymentMethod] = useState('upi'); // upi, cash, fastag
  const [upiId, setUpiId] = useState('customer@okaxis');
  const [upiVerified, setUpiVerified] = useState(false);
  const [fastagId, setFastagId] = useState('IND-TAG-98234');
  const [specialNotes, setSpecialNotes] = useState('');

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  // Calculation
  const activeHours = parseFloat(durationHours) || 1;
  const calculatedTotalRs = Math.round(activeHours * HOURLY_RATE);

  useEffect(() => {
    vehicleService.getAll()
      .then((res) => {
        setRegisteredVehicles(res.data);
        if (res.data.length > 0) {
          setUseRegisteredVehicle(true);
          setSelectedVehicleId(res.data[0].id);
          setLicensePlate(res.data[0].license_plate);
          setVehicleModel(`${res.data[0].make} ${res.data[0].model}`);
          setVehicleType(res.data[0].vehicle_type || 'Sedan');
        }
      })
      .catch(() => {});
  }, []);

  const handleSelectVehicle = (v) => {
    setSelectedVehicleId(v.id);
    setLicensePlate(v.license_plate);
    setVehicleModel(`${v.make} ${v.model}`);
    setVehicleType(v.vehicle_type || 'Sedan');
  };

  const handleGetLocation = () => {
    if (!navigator.geolocation) {
      setLocationStatus('Geolocation is not supported by your browser.');
      return;
    }
    setLocating(true);
    setLocationStatus('Accessing device GPS location...');
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const { latitude, longitude } = pos.coords;
        setUserLocation({ lat: latitude, lng: longitude });
        setLocating(false);
        setLocationStatus(`GPS Verified: ${latitude.toFixed(4)}° N, ${longitude.toFixed(4)}° E (Near ${selectedHotel})`);
      },
      (err) => {
        setLocating(false);
        setLocationStatus('Location permission denied or unavailable. Using selected venue coordinates.');
      },
      { timeout: 8000 }
    );
  };

  const handleSelectVenue = (venue) => {
    setSelectedHotel(venue.name);
    setHotelAddress(venue.address);
    setCustomHotel('');
  };

  const handleBookSession = async (e) => {
    e.preventDefault();
    setError('');

    const finalPlate = licensePlate.trim().toUpperCase();
    if (!finalPlate) {
      setError('Please provide vehicle registration / license plate number.');
      return;
    }

    const finalHotelName = customHotel.trim() || selectedHotel;
    if (!finalHotelName) {
      setError('Please select or specify the hotel/restaurant.');
      return;
    }

    setLoading(true);
    try {
      const payload = {
        vehicle_id: useRegisteredVehicle && selectedVehicleId ? selectedVehicleId : null,
        customer_name: customerName.trim() || user?.full_name || 'Customer',
        vehicle_plate: finalPlate,
        vehicle_model: vehicleModel.trim() || `${vehicleType} Vehicle`,
        hotel_name: finalHotelName,
        hotel_address: hotelAddress,
        duration_hours: activeHours,
        hourly_rate: HOURLY_RATE,
        payment_method: paymentMethod,
        payment_status: paymentMethod === 'cash' ? 'cash_on_arrival' : 'paid',
        notes: specialNotes.trim()
      };

      const res = await ticketService.create(payload);
      navigate(`/customer/ticket/${res.data.ticket_uuid}`);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to complete valet booking.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-8 pb-12">
      {/* Header Banner */}
      <div className="text-center space-y-2">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-sky-50 border border-sky-200 text-sky-700 text-xs font-bold tracking-wide uppercase">
          <Sparkles className="w-3.5 h-3.5 text-sky-600" />
          Seamless Customer Valet Pass
        </div>
        <h1 className="text-3xl sm:text-4xl font-extrabold text-slate-900">
          Book Valet Parking &amp; Pay at Entry
        </h1>
        <p className="text-sm text-slate-600 max-w-xl mx-auto">
          Fast, transparent vehicle registration with live venue GPS mapping, flat ₹{HOURLY_RATE}/hr duration pricing, and instant entry settlement.
        </p>
      </div>

      {error && (
        <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center gap-2 font-medium">
          <AlertCircle className="w-4 h-4 flex-shrink-0 text-rose-600" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleBookSession} className="space-y-6">
        {/* Step 1: Vehicle & Owner Registration */}
        <div className="p-6 rounded-3xl glass-panel space-y-4">
          <div className="flex items-center gap-2.5 pb-3 border-b border-slate-200">
            <div className="w-9 h-9 rounded-xl bg-sky-50 text-sky-600 flex items-center justify-center font-bold">
              1
            </div>
            <div>
              <h2 className="text-base font-extrabold text-slate-900">Register Your Vehicle &amp; Name</h2>
              <p className="text-xs text-slate-500">Quick identity link for automated attendant check-in</p>
            </div>
          </div>

          {registeredVehicles.length > 0 && (
            <div className="space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-700">Choose from saved vehicles:</span>
                <button
                  type="button"
                  onClick={() => {
                    setUseRegisteredVehicle(!useRegisteredVehicle);
                    if (useRegisteredVehicle) {
                      setLicensePlate('');
                      setVehicleModel('');
                    }
                  }}
                  className="text-sky-600 hover:text-sky-700 font-bold"
                >
                  {useRegisteredVehicle ? '+ Enter Different Vehicle' : 'Use Saved Vehicle'}
                </button>
              </div>

              {useRegisteredVehicle && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                  {registeredVehicles.map((v) => (
                    <div
                      key={v.id}
                      onClick={() => handleSelectVehicle(v)}
                      className={`p-3.5 rounded-2xl border cursor-pointer transition flex items-center justify-between ${
                        selectedVehicleId === v.id
                          ? 'bg-sky-50 border-sky-500 shadow-sm'
                          : 'bg-white border-slate-200 hover:border-slate-300'
                      }`}
                    >
                      <div className="flex items-center gap-2.5">
                        <Car className={`w-5 h-5 ${selectedVehicleId === v.id ? 'text-sky-600' : 'text-slate-400'}`} />
                        <div>
                          <p className="font-bold text-sm text-slate-900">{v.make} {v.model}</p>
                          <p className="text-xs font-mono font-semibold text-sky-700">{v.license_plate}</p>
                        </div>
                      </div>
                      <span className="text-[10px] uppercase font-bold px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                        {v.vehicle_type || 'Car'}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1.5 uppercase font-mono">
                Your Full Name
              </label>
              <input
                type="text"
                required
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
                placeholder="e.g. Ranvijay Yadav"
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 focus:border-sky-500 focus:ring-2 focus:ring-sky-100 text-sm text-slate-900 outline-none transition"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1.5 uppercase font-mono">
                Vehicle Registration No. (Plate)
              </label>
              <input
                type="text"
                required
                value={licensePlate}
                onChange={(e) => setLicensePlate(e.target.value.toUpperCase())}
                placeholder="e.g. DL 01 AB 1234 or UP85W1234"
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 focus:border-sky-500 focus:ring-2 focus:ring-sky-100 text-sm font-mono font-bold text-slate-900 outline-none uppercase transition"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1.5 uppercase font-mono">
                Vehicle Make &amp; Model
              </label>
              <input
                type="text"
                required
                value={vehicleModel}
                onChange={(e) => setVehicleModel(e.target.value)}
                placeholder="e.g. Mahindra Bolero Neo, Hyundai Creta, Honda City"
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 focus:border-sky-500 focus:ring-2 focus:ring-sky-100 text-sm text-slate-900 outline-none transition"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1.5 uppercase font-mono">
                Vehicle Category
              </label>
              <select
                value={vehicleType}
                onChange={(e) => setVehicleType(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 focus:border-sky-500 text-sm text-slate-900 outline-none transition bg-white"
              >
                <option value="Sedan">Sedan (Standard)</option>
                <option value="SUV">SUV / Compact SUV</option>
                <option value="Hatchback">Hatchback</option>
                <option value="Luxury">Luxury / Sports Car</option>
                <option value="EV">Electric Vehicle (EV)</option>
              </select>
            </div>
          </div>
        </div>

        {/* Step 2: Hotel / Restaurant Selection & Google Maps GPS */}
        <div className="p-6 rounded-3xl glass-panel space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-200 flex-wrap gap-2">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-xl bg-emerald-50 text-emerald-700 flex items-center justify-center font-bold">
                2
              </div>
              <div>
                <h2 className="text-base font-extrabold text-slate-900">Select Hotel / Restaurant / Venue</h2>
                <p className="text-xs text-slate-500">Choose where you are residing or dining</p>
              </div>
            </div>

            {/* GPS Location Button */}
            <button
              type="button"
              onClick={handleGetLocation}
              disabled={locating}
              className="px-3.5 py-2 rounded-xl bg-emerald-50 hover:bg-emerald-100 text-emerald-800 text-xs font-bold border border-emerald-200 flex items-center gap-1.5 transition shadow-sm"
            >
              <Navigation className={`w-3.5 h-3.5 text-emerald-600 ${locating ? 'animate-spin' : ''}`} />
              {locating ? 'Locating...' : 'Use My Live GPS Location'}
            </button>
          </div>

          {locationStatus && (
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700 flex items-center gap-2">
              <MapPin className="w-4 h-4 text-emerald-600 flex-shrink-0" />
              <span>{locationStatus}</span>
            </div>
          )}

          {/* Popular Venue Cards */}
          <div className="space-y-2">
            <label className="text-xs font-bold text-slate-700 uppercase font-mono block">
              Featured Hotels &amp; Dining Locations Near You
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {POPULAR_VENUES.map((venue) => {
                const isSelected = selectedHotel === venue.name;
                return (
                  <div
                    key={venue.name}
                    onClick={() => handleSelectVenue(venue)}
                    className={`p-3.5 rounded-2xl border cursor-pointer transition space-y-1.5 ${
                      isSelected
                        ? 'bg-emerald-50 border-emerald-500 shadow-sm'
                        : 'bg-white border-slate-200 hover:border-slate-300'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-lg">{venue.icon}</span>
                      <span className="text-[10px] font-mono font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
                        {venue.distance}
                      </span>
                    </div>
                    <p className="font-bold text-xs text-slate-900 leading-snug">{venue.name}</p>
                    <p className="text-[11px] text-slate-500 leading-tight">{venue.address}</p>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Custom Venue Input */}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">
              Or Type Any Other Hotel / Restaurant Name:
            </label>
            <div className="flex gap-2">
              <div className="relative flex-1">
                <Building2 className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
                <input
                  type="text"
                  value={customHotel}
                  onChange={(e) => {
                    setCustomHotel(e.target.value);
                    if (e.target.value) {
                      setSelectedHotel(e.target.value);
                      setHotelAddress('Customer Designated Location');
                    }
                  }}
                  placeholder="e.g. Radisson Blu Hotel, ITC Maurya, Cafe Delhi Heights"
                  className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-200 focus:border-sky-500 text-xs text-slate-900 outline-none"
                />
              </div>
              <a
                href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(customHotel || selectedHotel)}`}
                target="_blank"
                rel="noreferrer"
                className="px-3.5 py-2.5 rounded-xl bg-white border border-slate-200 hover:border-sky-300 text-slate-700 text-xs font-semibold flex items-center gap-1.5 transition whitespace-nowrap shadow-sm"
                title="View on Google Maps"
              >
                <MapPin className="w-3.5 h-3.5 text-rose-500" />
                Google Maps
              </a>
            </div>
          </div>
        </div>

        {/* Step 3: Duration & Calculation (₹30 / hour) */}
        <div className="p-6 rounded-3xl glass-panel space-y-5">
          <div className="flex items-center justify-between pb-3 border-b border-slate-200 flex-wrap gap-2">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-xl bg-indigo-50 text-indigo-700 flex items-center justify-center font-bold">
                3
              </div>
              <div>
                <h2 className="text-base font-extrabold text-slate-900">Set Duration &amp; Calculate Fare</h2>
                <p className="text-xs text-slate-500">Transparent flat rate: <strong>₹{HOURLY_RATE} per hour</strong></p>
              </div>
            </div>
            <div className="px-3 py-1 rounded-full bg-indigo-50 border border-indigo-200 text-indigo-700 font-mono text-xs font-bold">
              RATE: ₹{HOURLY_RATE} / HOUR
            </div>
          </div>

          {/* Duration Presets */}
          <div className="space-y-3">
            <label className="text-xs font-bold text-slate-700 uppercase font-mono block">
              Estimated Stay Duration:
            </label>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {[
                { hours: 1, label: '1 Hour', desc: 'Short Drop-off' },
                { hours: 2, label: '2 Hours', desc: 'Dining / Meeting' },
                { hours: 4, label: '4 Hours', desc: 'Event / Party' },
                { hours: 8, label: '8 Hours', desc: 'Hotel Overstay' },
              ].map((slot) => {
                const isSelected = durationHours === slot.hours;
                return (
                  <button
                    key={slot.hours}
                    type="button"
                    onClick={() => {
                      setDurationHours(slot.hours);
                      setCustomHoursInput('');
                    }}
                    className={`p-3.5 rounded-2xl border text-left transition ${
                      isSelected
                        ? 'bg-indigo-50 border-indigo-500 shadow-sm'
                        : 'bg-white border-slate-200 hover:border-slate-300'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-extrabold text-sm text-slate-900">{slot.label}</span>
                      <Clock className={`w-3.5 h-3.5 ${isSelected ? 'text-indigo-600' : 'text-slate-400'}`} />
                    </div>
                    <p className="text-[11px] text-slate-500 mt-0.5">{slot.desc}</p>
                    <p className="text-xs font-mono font-bold text-indigo-700 mt-2">
                      ₹{slot.hours * HOURLY_RATE}
                    </p>
                  </button>
                );
              })}
            </div>

            {/* Custom Hours Input */}
            <div className="flex items-center gap-3 pt-1">
              <label className="text-xs font-semibold text-slate-600 whitespace-nowrap">
                Or Custom Hours:
              </label>
              <input
                type="number"
                min="0.5"
                max="72"
                step="0.5"
                value={customHoursInput}
                onChange={(e) => {
                  const val = e.target.value;
                  setCustomHoursInput(val);
                  if (val && parseFloat(val) > 0) {
                    setDurationHours(parseFloat(val));
                  }
                }}
                placeholder="e.g. 3.5"
                className="w-28 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-bold text-slate-900 focus:border-indigo-500 outline-none"
              />
              <span className="text-xs text-slate-500">hours</span>
            </div>
          </div>

          {/* Live Fare Calculation Box */}
          <div className="p-4 rounded-2xl bg-gradient-to-br from-indigo-50/70 via-slate-50 to-sky-50 border border-indigo-200 space-y-2">
            <div className="flex items-center justify-between text-xs text-slate-700">
              <span>Duration Time ({activeHours} hr{activeHours > 1 ? 's' : ''} × ₹{HOURLY_RATE}/hr):</span>
              <span className="font-mono font-bold text-slate-900">₹{(activeHours * HOURLY_RATE).toFixed(2)}</span>
            </div>
            <div className="flex items-center justify-between text-xs text-slate-700">
              <span>AI Camera Scan &amp; Geofence Sentry:</span>
              <span className="font-semibold text-emerald-600">FREE INCLUDED</span>
            </div>
            <div className="pt-2 border-t border-indigo-200/80 flex items-center justify-between">
              <div>
                <span className="font-extrabold text-sm text-slate-900">Total Entry Payable Amount:</span>
                <p className="text-[11px] text-slate-500">Fixed rate calculated for {selectedHotel}</p>
              </div>
              <div className="text-right">
                <span className="text-2xl font-extrabold text-indigo-700 font-mono">
                  ₹{calculatedTotalRs}
                </span>
                <span className="text-[10px] text-slate-400 block">INR (Taxes Included)</span>
              </div>
            </div>
          </div>
        </div>

        {/* Step 4: Pay at Entry Point via UPI / Cash / FASTag */}
        <div className="p-6 rounded-3xl glass-panel space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-200 flex-wrap gap-2">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-xl bg-purple-50 text-purple-700 flex items-center justify-center font-bold">
                4
              </div>
              <div>
                <h2 className="text-base font-extrabold text-slate-900">Pay at Entry Point</h2>
                <p className="text-xs text-slate-500">Select payment method at valet gate handover</p>
              </div>
            </div>
            <span className="px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-bold">
              ZERO WAITING AT RETRIEVAL
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {[
              {
                id: 'upi',
                label: 'UPI / QR Code',
                sub: 'GPay, PhonePe, Paytm',
                icon: Smartphone,
                color: 'text-sky-600',
                badge: 'Fastest'
              },
              {
                id: 'cash',
                label: 'Cash at Portico',
                sub: 'Pay physical cash to valet',
                icon: Banknote,
                color: 'text-emerald-600',
                badge: 'Offline'
              },
              {
                id: 'fastag',
                label: 'FASTag Auto-Debit',
                sub: 'Direct RFID barrier debit',
                icon: Zap,
                color: 'text-purple-600',
                badge: 'Automated'
              }
            ].map((method) => {
              const Icon = method.icon;
              const isSelected = paymentMethod === method.id;
              return (
                <button
                  key={method.id}
                  type="button"
                  onClick={() => setPaymentMethod(method.id)}
                  className={`p-4 rounded-2xl border text-left transition space-y-2 ${
                    isSelected
                      ? 'bg-purple-50 border-purple-500 shadow-sm'
                      : 'bg-white border-slate-200 hover:border-slate-300'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <Icon className={`w-5 h-5 ${method.color}`} />
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
                      {method.badge}
                    </span>
                  </div>
                  <div>
                    <p className="font-extrabold text-sm text-slate-900">{method.label}</p>
                    <p className="text-[11px] text-slate-500">{method.sub}</p>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Method-specific interactive input */}
          {paymentMethod === 'upi' && (
            <div className="p-4 rounded-2xl bg-sky-50/80 border border-sky-200 space-y-2">
              <label className="text-xs font-bold text-sky-900 block">
                Enter Your UPI ID (or scan attendant QR on entry):
              </label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={upiId}
                  onChange={(e) => { setUpiId(e.target.value); setUpiVerified(false); }}
                  placeholder="name@okaxis or yournumber@upi"
                  className="flex-1 px-3.5 py-2 rounded-xl bg-white border border-slate-200 text-xs font-mono font-semibold text-slate-900 outline-none"
                />
                <button
                  type="button"
                  onClick={() => {
                    if (!upiId.includes('@') || upiId.trim().length < 5) {
                      setError('Please enter a valid UPI ID (e.g. name@okaxis).');
                      return;
                    }
                    setError('');
                    setUpiVerified(true);
                  }}
                  className={`px-3.5 py-2 rounded-xl text-white text-xs font-bold transition ${
                    upiVerified ? 'bg-emerald-600 hover:bg-emerald-700' : 'bg-sky-600 hover:bg-sky-700'
                  }`}
                >
                  {upiVerified ? 'Verified ✓' : 'Verify UPI'}
                </button>
              </div>
              <p className="text-[11px] text-sky-700">
                You will receive a ₹{calculatedTotalRs} payment request on your UPI app upon vehicle handover.
              </p>
            </div>
          )}

          {paymentMethod === 'cash' && (
            <div className="p-4 rounded-2xl bg-emerald-50/80 border border-emerald-200 text-xs text-emerald-800 space-y-1">
              <p className="font-bold">Cash Payment Option Selected:</p>
              <p>Hand over exact physical cash of <strong>₹{calculatedTotalRs}</strong> to the valet attendant at the entrance gate. The digital receipt will immediately mark as verified.</p>
            </div>
          )}

          {paymentMethod === 'fastag' && (
            <div className="p-4 rounded-2xl bg-purple-50/80 border border-purple-200 space-y-2 text-xs">
              <label className="font-bold text-purple-900 block">
                Linked Vehicle FASTag RFID Tag ID:
              </label>
              <input
                type="text"
                value={fastagId}
                onChange={(e) => setFastagId(e.target.value)}
                className="w-full px-3.5 py-2 rounded-xl bg-white border border-slate-200 font-mono text-xs font-bold text-slate-900 outline-none"
              />
              <p className="text-[11px] text-purple-700">
                Barrier camera will read RFID tag and automatically deduct ₹{calculatedTotalRs} via NHAI / Bank FASTag wallet.
              </p>
            </div>
          )}

          {/* Notes */}
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1.5 uppercase font-mono">
              Special Handling Instructions (Optional)
            </label>
            <input
              type="text"
              value={specialNotes}
              onChange={(e) => setSpecialNotes(e.target.value)}
              placeholder="e.g. Keep AC off, delicate front bumper, key left in cup holder"
              className="w-full px-3.5 py-2 rounded-xl border border-slate-200 focus:border-sky-500 text-xs text-slate-900 outline-none"
            />
          </div>
        </div>

        {/* Submit Button */}
        <div className="pt-2">
          <button
            type="submit"
            disabled={loading}
            className="w-full py-4 rounded-2xl bg-gradient-to-r from-sky-500 via-blue-600 to-indigo-600 text-white font-extrabold text-base shadow-xl shadow-blue-500/25 hover:opacity-95 transition flex items-center justify-center gap-2"
          >
            <Shield className="w-5 h-5" />
            {loading ? 'Confirming & Generating Valet Pass...' : `Confirm & Pay ₹${calculatedTotalRs} for ${selectedHotel}`}
          </button>
          <p className="text-center text-xs text-slate-500 mt-2">
            Protected by 4-Angle AI Camera Condition Scan &amp; Real-time GPS Geofence Security
          </p>
        </div>
      </form>
    </div>
  );
};

export default BookValet;
