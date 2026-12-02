import SwiftUI

/// The solved case: the answer, the evidence that proves it, and what to see next.
struct EndView: View {
    @Environment(GameModel.self) private var game

    var body: some View {
        @Bindable var game = game
        ScrollView {
            VStack(alignment: .leading, spacing: 32) {
                VStack(alignment: .leading, spacing: 8) {
                    Text("Case closed")
                        .font(.subheadline)
                        .foregroundStyle(Palette.muted)
                    Text(game.theCase?.title ?? "Your case")
                        .font(.serif(.largeTitle, weight: .medium))
                        .foregroundStyle(Palette.ink)
                }

                if let theCase = game.theCase {
                    QuestionCard(question: theCase.question)
                }

                if let ending = game.ending {
                    VStack(alignment: .leading, spacing: 12) {
                        Text("The answer")
                            .font(.headline)
                            .foregroundStyle(Palette.ink)
                        NarrationText(segments: ending.solution)
                        Text("Text in rust quotes the museum's records.")
                            .font(.caption)
                            .foregroundStyle(Palette.muted)
                    }
                }

                VStack(alignment: .leading, spacing: 20) {
                    Text("Your evidence")
                        .font(.headline)
                        .foregroundStyle(Palette.ink)
                    ForEach(Array(game.notes.enumerated()), id: \.element.id) { i, note in
                        NoteRow(number: i + 1, note: note)
                    }
                }

                if let next = game.ending?.nextQuestion, !next.isEmpty {
                    QuestionCard(question: next, label: "Still open")
                }

                if let explore = game.ending?.explore {
                    KeepExploring(explore: explore)
                }

                VStack(alignment: .leading, spacing: 12) {
                    Text("How did you like this case?")
                        .font(.headline)
                        .foregroundStyle(Palette.ink)
                    HStack(spacing: 8) {
                        ForEach(1...5, id: \.self) { star in
                            Button {
                                game.rating = star
                            } label: {
                                Image(systemName: star <= game.rating ? "star.fill" : "star")
                                    .font(.title2)
                                    .foregroundStyle(star <= game.rating ? Palette.rust : Palette.muted)
                                    .frame(width: 44, height: 44)
                            }
                            .accessibilityLabel("\(star) star\(star == 1 ? "" : "s")")
                        }
                    }
                    .sensoryFeedback(.selection, trigger: game.rating)
                }
            }
            .padding(24)
        }
        .scrollIndicators(.hidden)
        .safeAreaInset(edge: .bottom) {
            Button("New case") { game.backToWelcome() }
                .buttonStyle(PrimaryButtonStyle())
                .padding(.horizontal, 24)
                .padding(.vertical, 12)
                .background(Palette.paper)
        }
    }
}

/// What to do after the case: more objects nearby, rooms not seen yet, and the museum's
/// online pages for the objects the visitor found.
private struct KeepExploring: View {
    let explore: Explore

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Keep exploring")
                .font(.headline)
                .foregroundStyle(Palette.ink)

            if !explore.stillToDiscover.isEmpty {
                VStack(alignment: .leading, spacing: 12) {
                    Text("These fit your topic too")
                        .font(.subheadline)
                        .foregroundStyle(Palette.muted)
                    ForEach(explore.stillToDiscover, id: \.self) { s in
                        HStack(spacing: 12) {
                            Thumbnail(url: s.imageURL)
                            VStack(alignment: .leading, spacing: 4) {
                                Text(s.name)
                                    .font(.serif(.body))
                                    .foregroundStyle(Palette.ink)
                                Text(s.location)
                                    .font(.caption)
                                    .foregroundStyle(Palette.muted)
                            }
                            .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }
            }

            if !explore.roomsNotVisited.isEmpty {
                VStack(alignment: .leading, spacing: 4) {
                    Text("Rooms nearby you haven't seen yet")
                        .font(.subheadline.weight(.medium))
                        .foregroundStyle(Palette.ink)
                    ForEach(explore.roomsNotVisited, id: \.self) { room in
                        Text(room)
                            .font(.subheadline)
                            .foregroundStyle(Palette.muted)
                    }
                }
            }

            if !explore.readMore.isEmpty {
                VStack(alignment: .leading, spacing: 8) {
                    Text("Read more in the museum's online collection")
                        .font(.subheadline.weight(.medium))
                        .foregroundStyle(Palette.ink)
                    ForEach(explore.readMore, id: \.self) { link in
                        Link(destination: link.url) {
                            Label(link.name, systemImage: "arrow.up.right")
                                .font(.subheadline)
                                .multilineTextAlignment(.leading)
                        }
                        .tint(Palette.rust)
                    }
                }
            }
        }
    }
}

#Preview {
    EndView().environment(GameModel())
}
