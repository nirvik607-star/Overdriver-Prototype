import SwiftUI
import CoreLocation
import AVFoundation

@Observable
final class ShiftLocationTracker: NSObject, CLLocationManagerDelegate {
    private let manager = CLLocationManager()
    private var lastLocation: CLLocation?
    var milesDriven: Double = 0.0
    var isTracking = false

    override init() {
        super.init()
        manager.delegate = self
        manager.desiredAccuracy = kCLLocationAccuracyBestForNavigation
        manager.distanceFilter = 25
    }

    func start() {
        manager.requestWhenInUseAuthorization()
        milesDriven = 0.0
        lastLocation = nil
        isTracking = true
        manager.startUpdatingLocation()
    }

    func stop() {
        isTracking = false
        manager.stopUpdatingLocation()
    }

    func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        guard isTracking, let latest = locations.last else { return }
        if let prev = lastLocation {
            milesDriven += latest.distance(from: prev) / 1609.344
        }
        lastLocation = latest
    }
}

struct ShiftDashboardView: View {
    @State private var tracker = ShiftLocationTracker()
    @State private var tiguanZeroMode = true
    @State private var shiftGoal = "180"
    @State private var shiftEarned = "0"
    @State private var referralCode = ""
    @State private var statusMsg = ""
    private let synth = AVSpeechSynthesizer()

    private var defaults: UserDefaults? { UserDefaults(suiteName: OverdriverConfig.suiteName) }
    private var lastVerdict: String { defaults?.string(forKey: "lastVerdict") ?? "—" }
    private var lastReason: String { defaults?.string(forKey: "lastReason") ?? "No offer scanned yet." }
    private var taxShield: Double { tracker.milesDriven * 0.76 }

    var body: some View {
        NavigationStack {
            List {
                Section("Shift Control (Tiguan Mode)") {
                    Toggle("Tiguan $0.00/mi Mode", isOn: $tiguanZeroMode)
                        .onChange(of: tiguanZeroMode) { _, newVal in
                            defaults?.set(newVal ? 0.0 : 0.208, forKey: "vehicleCpm")
                        }
                    HStack {
                        Text("Miles: \(tracker.milesDriven, specifier: "%.2f") mi")
                        Spacer()
                        Text("IRS Shield: $\(taxShield, specifier: "%.2f")")
                            .foregroundStyle(.green)
                    }
                    HStack {
                        TextField("Goal ($)", text: $shiftGoal).keyboardType(.decimalPad)
                        TextField("Earned ($)", text: $shiftEarned).keyboardType(.decimalPad)
                    }
                    Button(tracker.isTracking ? "Stop Shift" : "Start Shift") {
                        if tracker.isTracking { tracker.stop() } else { tracker.start() }
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(tracker.isTracking ? .red : .blue)
                }

                Section("Last Verdict") {
                    Text(lastVerdict).font(.title2.bold())
                    Text(lastReason).font(.subheadline)
                    HStack {
                        Button("Replay TTS") {
                            let u = AVSpeechUtterance(string: lastReason)
                            u.rate = 0.52
                            synth.speak(u)
                        }
                        Spacer()
                        Button("LONG_WAIT") {
                            statusMsg = "Logged LONG_WAIT feedback."
                        }
                        .tint(.orange)
                    }
                }

                Section("Referral Code (TESLA100 / HOURLY / MALL)") {
                    HStack {
                        TextField("Enter code", text: $referralCode)
                            .textInputAutocapitalization(.characters)
                        Button("Apply") {
                            statusMsg = "Applied \(referralCode.uppercased())"
                        }
                    }
                }

                if !statusMsg.isEmpty {
                    Section { Text(statusMsg).font(.caption).foregroundStyle(.secondary) }
                }
            }
            .navigationTitle("Overdriver")
        }
    }
}
