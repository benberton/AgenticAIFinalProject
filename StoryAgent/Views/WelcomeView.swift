import SwiftUI

struct WelcomeView: View {
    @Environment(GameModel.self) private var game

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            // The Smaragd, the museum's glass pavilion: the way down to the collection floor the case uses.
            VStack(alignment: .trailing, spacing: 6) {
                Color.clear
                    .frame(height: 340)       // runs up under the status bar
                    .overlay {
                        Image("MuseumSmaragd")
                            .resizable()
                            .scaledToFill()
                            .accessibilityLabel("The Smaragd, the glass entrance pavilion of Museum Rietberg")
                    }
                    .clipped()
                    // The logo in white on the photo, over a soft dark fade so it reads on the bushes
                    .overlay(alignment: .bottomLeading) {
                        RietbergLogo(height: 28, color: .white)
                            .padding(.horizontal, 24)
                            .padding(.top, 48)
                            .padding(.bottom, 20)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .background(LinearGradient(colors: [.black.opacity(0), .black.opacity(0.55)],
                                                       startPoint: .top, endPoint: .bottom))
                    }
                Text("Photo: Andreas Praefcke, CC BY 3.0")
                    .font(.caption2)
                    .foregroundStyle(Palette.muted)
                    .padding(.horizontal, 24)
            }

            VStack(alignment: .leading, spacing: 0) {
                Spacer(minLength: 24)

                VStack(alignment: .leading, spacing: 16) {
                    Text("Solve a case on the Smaragd floor")
                        .font(.serif(.largeTitle, weight: .medium))
                        .foregroundStyle(Palette.ink)
                        .fixedSize(horizontal: false, vertical: true)
                    Text("Pick a topic and get a case to solve. It leads you from China to Japan to Africa: follow the clues to real objects and collect evidence from the museum's own records. Three objects take about 30 minutes.")
                        .font(.body)
                        .foregroundStyle(Palette.muted)
                        .fixedSize(horizontal: false, vertical: true)
                }

                Spacer(minLength: 24)

                VStack(alignment: .leading, spacing: 14) {
                    Button("Start") { game.goToSetup() }
                        .buttonStyle(PrimaryButtonStyle())
                    Text("The case is written by AI. The evidence is quoted from Museum Rietberg's records.")
                        .font(.footnote)
                        .foregroundStyle(Palette.muted)
                }
                .padding(.bottom, 16)
            }
            .padding(.horizontal, 24)
        }
        .ignoresSafeArea(edges: .top)
    }
}

#Preview {
    WelcomeView().environment(GameModel())
}
