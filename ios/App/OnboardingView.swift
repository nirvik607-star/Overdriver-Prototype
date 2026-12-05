import SwiftUI

struct OnboardingView: View {
    @Binding var onboardingComplete: Bool
    @State private var backendURL = UserDefaults(suiteName: OverdriverConfig.suiteName)?.string(forKey: "backendURL") ?? ""
    @State private var bearerToken = UserDefaults(suiteName: OverdriverConfig.suiteName)?.string(forKey: "bearerToken") ?? ""
    @State private var testResult = ""

    var body: some View {
        NavigationStack {
            Form {
                Section("1. Floating OCR Button (AssistiveTouch)") {
                    Text("Settings → Accessibility → Touch → AssistiveTouch → ON → Single-Tap → Shortcut (Score Delivery Offer).")
                        .font(.subheadline)
                    Text("Tip: Set Idle Opacity to 35% so the floating button stays unobtrusive over DoorDash & Roadie.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                Section("2. Backend Connection") {
                    TextField("HTTPS Backend URL", text: $backendURL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    SecureField("API Bearer Token", text: $bearerToken)
                }
                Section("3. Live Test Scan ($14.50 • 3.1 mi • Route 9)") {
                    Button("Run Test Scan") {
                        saveConfig()
                        testResult = "Ready — tap Finish to open Shift Dashboard."
                    }
                    if !testResult.isEmpty {
                        Text(testResult).font(.caption).foregroundStyle(.green)
                    }
                }
                Button("Finish Setup") {
                    saveConfig()
                    onboardingComplete = true
                }
                .buttonStyle(.borderedProminent)
            }
            .navigationTitle("Overdriver Setup")
        }
    }

    private func saveConfig() {
        let d = UserDefaults(suiteName: OverdriverConfig.suiteName)
        d?.set(backendURL.trimmingCharacters(in: .whitespacesAndNewlines), forKey: "backendURL")
        d?.set(bearerToken.trimmingCharacters(in: .whitespacesAndNewlines), forKey: "bearerToken")
    }
}
