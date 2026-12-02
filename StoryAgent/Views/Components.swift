import SwiftUI

// MARK: - Buttons (square, black, as on the museum website)

struct PrimaryButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        PrimaryButtonBody(configuration: configuration)
    }

    private struct PrimaryButtonBody: View {
        let configuration: Configuration
        @Environment(\.isEnabled) private var isEnabled

        var body: some View {
            configuration.label
                .font(.body.weight(.medium))
                .frame(maxWidth: .infinity)
                .padding(.vertical, 16)
                .foregroundStyle(Palette.onAccent)
                .background(Palette.accent.opacity(isEnabled ? (configuration.isPressed ? 0.8 : 1) : 0.3))
        }
    }
}

struct SecondaryButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.body)
            .frame(maxWidth: .infinity)
            .padding(.vertical, 14)
            .foregroundStyle(configuration.isPressed ? Palette.onAccent : Palette.ink)
            .background(configuration.isPressed ? Palette.ink : Color.clear)
            .overlay(Rectangle().stroke(Palette.rule, lineWidth: 1))
            .contentShape(Rectangle())
    }
}

// MARK: - Cards

struct CardBackground: ViewModifier {
    func body(content: Content) -> some View {
        content
            .padding(16)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Palette.card)
            .overlay(Rectangle().stroke(Palette.line, lineWidth: 1))
    }
}

extension View {
    func card() -> some View { modifier(CardBackground()) }
}

// MARK: - Logo and disclaimer

struct RietbergLogo: View {
    var height: CGFloat = 22
    /// Ink on paper; white over a photo.
    var color: Color = Palette.ink

    var body: some View {
        Image("RietbergLogo")
            .resizable()
            .renderingMode(.template)
            .scaledToFit()
            .frame(height: height)
            .foregroundStyle(color)
            .accessibilityLabel("Museum Rietberg")
    }
}

/// Shown at the bottom of every screen.
struct StudentProjectFooter: View {
    var body: some View {
        Text("Student project, ETH Zürich. Not affiliated with or endorsed by Museum Rietberg.")
            .font(.caption2)
            .foregroundStyle(Palette.muted)
            .multilineTextAlignment(.center)
            .frame(maxWidth: .infinity)
            .padding(.horizontal, 24)
            .padding(.top, 8)
            .padding(.bottom, 4)
            .background(Palette.paper)
            .overlay(alignment: .top) { Rectangle().fill(Palette.line).frame(height: 1) }
    }
}

// MARK: - Photos

/// A museum photo, fitted inside its frame. `zoom` above 1 shows a close-up of the middle.
struct ObjectPhoto: View {
    let url: URL
    var zoom: CGFloat = 1

    var body: some View {
        AsyncImage(url: url) { phase in
            switch phase {
            case .success(let image):
                image.resizable().scaledToFit().scaleEffect(zoom)
            case .failure:
                Image(systemName: "photo").font(.title).foregroundStyle(Palette.muted)
            default:
                ProgressView()
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Palette.card)
    }
}

/// A small square photo for lists.
struct Thumbnail: View {
    let url: URL?
    var size: CGFloat = 64

    var body: some View {
        AsyncImage(url: url) { image in
            image.resizable().scaledToFit()
        } placeholder: {
            Palette.line
        }
        .frame(width: size, height: size)
        .background(Palette.card)
        .overlay(Rectangle().stroke(Palette.line, lineWidth: 1))
    }
}

// MARK: - Story text with quoted evidence

/// The detective's text in ink, quoted museum evidence in rust.
struct NarrationText: View {
    let segments: [Segment]

    var body: some View {
        Text(attributed)
            .font(.serif(.body))
            .lineSpacing(5)
            .foregroundStyle(Palette.story)
            .frame(maxWidth: .infinity, alignment: .leading)
            .fixedSize(horizontal: false, vertical: true)
    }

    private var attributed: AttributedString {
        var result = AttributedString()
        for (index, segment) in segments.enumerated() {
            if index > 0 { result += AttributedString(" ") }
            var part = AttributedString(segment.text)
            if case .fact = segment.kind { part.foregroundColor = Palette.fact }
            result += part
        }
        return result
    }
}
