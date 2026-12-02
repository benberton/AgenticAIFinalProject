import SwiftUI

struct WelcomeView: View {
    @Environment(GameModel.self) private var game

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            RietbergLogo(height: 24)
                .padding(.top, 20)

            Spacer()

            VStack(alignment: .leading, spacing: 16) {
                Text("Solve a case in the Africa rooms")
                    .font(.serif(.largeTitle, weight: .medium))
                    .foregroundStyle(Palette.ink)
                Text("Pick a topic and you get a case to solve. Follow the clues to real objects and collect evidence from the museum's own records. Three objects take about 30 minutes.")
                    .font(.body)
                    .foregroundStyle(Palette.muted)
            }

            Spacer()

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
}

#Preview {
    WelcomeView().environment(GameModel())
}
