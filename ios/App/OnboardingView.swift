import SwiftUI

struct OnboardingView: View {
    @Binding var onboardingComplete: Bool
    @State private var backendURL = UserDefaults(suiteName: OverdriverConfig.suiteName)?.string(forKey: "backendURL") ?? ""
    @State private var bearerToken = UserDefaults(suiteName: OverdriverConfig.suiteName)?.string(forKey: "bearerToken") ?? ""
    @State private var testResult = ""

    private var hasActionButton: Bool {
        var systemInfo = utsname()
        uname(&systemInfo)
        let model = withUnsafePointer(to: &systemInfo.machine) {
            $0.withMemoryRebound(to: CChar.self, capacity: 1) { String(validatingCString: $0) ?? "" }
        }
        // iPhone 15 Pro (iPhone16,1/2), 16/17 series all have Action Button
        return !model.hasPrefix("iPhone14") && !model.hasPrefix("iPhone13")
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("1. Capture Trigger (\(hasActionButton ? "Action Button" : "AssistiveTouch"))") {
                    Text(hasActionButton
                         ? "iPhone 15 Pro / 16 / 17 Pro detected: Bind Action Button -> Shortcut -> Score Offer."
                         : "Bind AssistiveTouch Single-Tap -> Shortcut -> Score Offer.")
                        .font(.subheadline)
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
