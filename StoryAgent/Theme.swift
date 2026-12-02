import SwiftUI
import UIKit

/// Colours based on the Museum Rietberg website: black on warm off-white,
/// light grey rules and a rust accent. Story text and museum facts use two
/// clearly different colours (business case, Section 9).
enum Palette {
    static let paper = Color(light: 0xFAFAF8, dark: 0x121211)
    static let card = Color(light: 0xFFFFFF, dark: 0x1C1C1B)
    static let ink = Color(light: 0x000000, dark: 0xF2F0EA)
    static let muted = Color(light: 0x6B6B68, dark: 0xA0A0A0)
    static let line = Color(light: 0xEBEBE6, dark: 0x33332F)
    static let rule = Color(light: 0x000000, dark: 0xF2F0EA)

    /// Rietberg's rust accent.
    static let rust = Color(light: 0xB65332, dark: 0xE0896A)

    /// Invented story text.
    static let story = ink
    /// Museum-approved facts.
    static let fact = rust

    /// Buttons are black, as on the museum website.
    static let accent = ink
    static let onAccent = paper
}

extension Color {
    init(light: UInt32, dark: UInt32) {
        self.init(uiColor: UIColor { traits in
            UIColor(hex: traits.userInterfaceStyle == .dark ? dark : light)
        })
    }
}

extension UIColor {
    convenience init(hex: UInt32) {
        self.init(
            red: CGFloat((hex >> 16) & 0xFF) / 255,
            green: CGFloat((hex >> 8) & 0xFF) / 255,
            blue: CGFloat(hex & 0xFF) / 255,
            alpha: 1
        )
    }
}

extension Font {
    /// Headings and story text: serif, standing in for the museum's Academica.
    static func serif(_ style: Font.TextStyle, weight: Font.Weight = .regular) -> Font {
        .system(style, design: .serif, weight: weight)
    }
}
