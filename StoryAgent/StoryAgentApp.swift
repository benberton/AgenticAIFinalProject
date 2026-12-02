import SwiftUI

@main
struct StoryAgentApp: App {
    @State private var game = GameModel()

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(game)
                .tint(Palette.accent)
        }
    }
}

struct RootView: View {
    @Environment(GameModel.self) private var game

    var body: some View {
        VStack(spacing: 0) {
            ZStack {
                Palette.paper.ignoresSafeArea()
                switch game.screen {
                case .welcome: WelcomeView().transition(.opacity)
                case .setup: SetupView().transition(.move(edge: .trailing).combined(with: .opacity))
                case .story: StoryView().transition(.opacity)
                case .end: EndView().transition(.opacity)
                }
            }
            .animation(.easeInOut(duration: 0.3), value: game.screen)
            StudentProjectFooter()
        }
        .background(Palette.paper.ignoresSafeArea())
    }
}
