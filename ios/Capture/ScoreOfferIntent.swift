import AppIntents
import AVFoundation
import Foundation
import UIKit
import Vision

struct IngestResponse: Decodable {
    let ingest_id: String
    let platform: String
    let doc_type: String
    let verdict: String
    let confidence: Double
    let est_hourly_usd: Double
    let est_dollars_per_mile: Double
    let deadhead_miles_to_hotspot: Double
    let spoken_reason: String
}

enum OverdriverConfig {
    static let suiteName = "group.com.nirvikpatel.overdriver"
    static var baseURL: String {
        UserDefaults(suiteName: suiteName)?.string(forKey: "backendURL") ?? "https://YOUR_TUNNEL_URL"
    }
    static var bearerToken: String {
        UserDefaults(suiteName: suiteName)?.string(forKey: "bearerToken") ?? ""
    }
    static var vehicleCpm: Double {
        UserDefaults(suiteName: suiteName)?.object(forKey: "vehicleCpm") as? Double ?? 0.0
    }
}

struct ScoreOfferIntent: AppIntent {
    static let title: LocalizedStringResource = "Score Delivery Offer"
    static let description = IntentDescription("Runs on-device OCR on a screenshot and speaks the Overdriver verdict.")

    @Parameter(title: "Screenshot")
    var screenshot: IntentFile

    func perform() async throws -> some IntentResult & ProvidesDialog {
        guard let image = UIImage(data: screenshot.data), let cgImage = image.cgImage else {
            return .result(dialog: "Could not read screenshot.")
        }

        let ocrText = try await recognizeText(cgImage: cgImage)
        let verdict = try await postIngest(rawText: ocrText)

        await MainActor.run {
            let defaults = UserDefaults(suiteName: OverdriverConfig.suiteName)
            defaults?.set(verdict.verdict, forKey: "lastVerdict")
            defaults?.set(verdict.spoken_reason, forKey: "lastReason")
            defaults?.set(verdict.ingest_id, forKey: "lastIngestId")
            defaults?.set(verdict.est_hourly_usd, forKey: "lastHourly")
            speak(verdict.spoken_reason)
        }

        return .result(dialog: IntentDialog(stringLiteral: "\(verdict.verdict): \(verdict.spoken_reason)"))
    }

    private func recognizeText(cgImage: CGImage) async throws -> String {
        try await withCheckedThrowingContinuation { cont in
            let request = VNRecognizeTextRequest { req, err in
                if let err { cont.resume(throwing: err); return }
                let lines = (req.results as? [VNRecognizedTextObservation])?
                    .compactMap { $0.topCandidates(1).first?.string } ?? []
                cont.resume(returning: lines.joined(separator: "\n"))
            }
            request.recognitionLevel = .fast
            let handler = VNImageRequestHandler(cgImage: cgImage)
            do { try handler.perform([request]) } catch { cont.resume(throwing: error) }
        }
    }

    private func postIngest(rawText: String) async throws -> IngestResponse {
        guard let url = URL(string: "\(OverdriverConfig.baseURL)/v1/ingest") else {
            throw URLError(.badURL)
        }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !OverdriverConfig.bearerToken.isEmpty {
            req.setValue("Bearer \(OverdriverConfig.bearerToken)", forHTTPHeaderField: "Authorization")
        }
        let body: [String: Any] = [
            "raw_ocr_text": rawText,
            "vehicle_cpm_usd": OverdriverConfig.vehicleCpm,
            "source": "ios_app_intent"
        ]
        req.httpBody = try JSONSerialization.data(withJSONObject: body)
        let (data, _) = try await URLSession.shared.data(for: req)
        return try JSONDecoder().decode(IngestResponse.self, from: data)
    }

    @MainActor
    private func speak(_ text: String) {
        let synth = AVSpeechSynthesizer()
        let utterance = AVSpeechUtterance(string: text)
        utterance.rate = 0.52
        synth.speak(utterance)
    }
}
