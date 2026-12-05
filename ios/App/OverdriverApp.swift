import SwiftUI
import CoreLocation
import AVFoundation

@main
struct OverdriverApp: App {
    var body: some Scene {
        WindowGroup {
            ContentView()
        }
    }
}

struct ContentView: View {
    @AppStorage("onboardingComplete", store: UserDefaults(suiteName: OverdriverConfig.suiteName))
    private var onboardingComplete = false

    var body: some View {
        if onboardingComplete {
            ShiftDashboardView()
        } else {
            OnboardingView(onboardingComplete: $onboardingComplete)
        }
    }
}
