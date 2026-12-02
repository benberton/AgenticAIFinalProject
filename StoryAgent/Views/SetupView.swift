import SwiftUI

/// Quick choices before the story starts. Everything is optional for now,
/// so the prototype can be clicked through.
struct SetupView: View {
    @Environment(GameModel.self) private var game
    @FocusState private var interestFocused: Bool

    private let suggestions = ["Animals", "Masks", "Music", "Jewellery", "Gold", "Spoons"]

    var body: some View {
        @Bindable var game = game
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                Text("Your case")
                    .font(.serif(.largeTitle, weight: .medium))
                    .foregroundStyle(Palette.ink)

                OptionSection(title: "How much time do you have?", selection: $game.prefs.length)
                OptionSection(title: "Who is playing?", selection: $game.prefs.age)

                VStack(alignment: .leading, spacing: 10) {
                    Text("What should the case be about?")
                        .font(.headline)
                        .foregroundStyle(Palette.ink)
                    TextField("e.g. animals, masks, music", text: $game.prefs.interest)
                        .focused($interestFocused)
                        .submitLabel(.done)
                        .padding(14)
                        .background(Palette.card)
                        .overlay(Rectangle().stroke(interestFocused ? Palette.rule : Palette.line, lineWidth: 1))
                    ScrollView(.horizontal) {
                        HStack(spacing: 8) {
                            ForEach(suggestions, id: \.self) { word in
                                Button(word) {
                                    game.prefs.interest = word
                                    interestFocused = false
                                }
                                .font(.subheadline)
                                .foregroundStyle(Palette.ink)
                                .padding(.horizontal, 12)
                                .padding(.vertical, 7)
                                .overlay(Rectangle().stroke(Palette.line, lineWidth: 1))
                            }
                        }
                        .padding(1)
                    }
                    .scrollIndicators(.hidden)
                }
            }
            .padding(.horizontal, 24)
            .padding(.vertical, 16)
        }
        .scrollIndicators(.hidden)
        .scrollDismissesKeyboard(.interactively)
        .safeAreaInset(edge: .top) {
            HStack {
                Button {
                    game.backToWelcome()
                } label: {
                    Label("Back", systemImage: "chevron.left")
                        .font(.body)
                        .foregroundStyle(Palette.ink)
                }
                Spacer()
                RietbergLogo(height: 16)
            }
            .padding(.horizontal, 24)
            .padding(.vertical, 10)
            .background(Palette.paper)
        }
        .safeAreaInset(edge: .bottom) {
            Button("Open the case") { game.beginStory() }
                .buttonStyle(PrimaryButtonStyle())
                .padding(.horizontal, 24)
                .padding(.vertical, 12)
                .background(Palette.paper)
        }
    }
}

private struct OptionSection<Option: PickerOption>: View {
    let title: String
    @Binding var selection: Option?

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(title)
                .font(.headline)
                .foregroundStyle(Palette.ink)
            VStack(spacing: 0) {
                ForEach(Option.allCases) { option in
                    OptionRow(title: option.title, detail: option.detail, isSelected: selection == option) {
                        selection = option
                    }
                    if option != Option.allCases.last {
                        Rectangle().fill(Palette.line).frame(height: 1)
                    }
                }
            }
            .background(Palette.card)
            .overlay(Rectangle().stroke(Palette.line, lineWidth: 1))
        }
    }
}

private struct OptionRow: View {
    let title: String
    let detail: String
    let isSelected: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 12) {
                Text(title)
                    .font(.body)
                    .foregroundStyle(Palette.ink)
                Spacer()
                Text(detail)
                    .font(.subheadline)
                    .foregroundStyle(Palette.muted)
                Image(systemName: isSelected ? "checkmark.circle.fill" : "circle")
                    .font(.title3)
                    .foregroundStyle(isSelected ? Palette.ink : Palette.line)
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 11)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .sensoryFeedback(.selection, trigger: isSelected)
    }
}

#Preview {
    SetupView().environment(GameModel())
}
