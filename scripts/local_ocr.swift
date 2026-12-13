// Local Chinese/English OCR for Easy Deal. No image bytes leave the machine.
import Foundation
import Vision
import ImageIO

guard CommandLine.arguments.count == 2 else { exit(2) }
let url = URL(fileURLWithPath: CommandLine.arguments[1]) as CFURL
guard let source = CGImageSourceCreateWithURL(url, nil),
      let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { exit(3) }

let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = true
let preferred = ["zh-Hans", "zh-Hans-CN", "en-US"]
if let supported = try? request.supportedRecognitionLanguages() {
    let selected = preferred.filter { supported.contains($0) }
    if !selected.isEmpty { request.recognitionLanguages = selected }
}
do {
    try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
} catch {
    fputs("Local Vision OCR failed: \(error)\n", stderr)
    exit(4)
}

let observations = (request.results ?? []).sorted {
    if abs($0.boundingBox.midY - $1.boundingBox.midY) > 0.015 {
        return $0.boundingBox.midY > $1.boundingBox.midY
    }
    return $0.boundingBox.minX < $1.boundingBox.minX
}
var lines: [String] = []
var confidences: [Float] = []
for observation in observations {
    if let candidate = observation.topCandidates(1).first {
        lines.append(candidate.string)
        confidences.append(candidate.confidence)
    }
}
let confidence = confidences.isEmpty ? 0 : confidences.reduce(0, +) / Float(confidences.count)
print(String(format: "CONFIDENCE=%.4f", confidence))
for line in lines { print(line) }
