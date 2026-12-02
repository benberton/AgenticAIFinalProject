import SwiftUI

/// The case, one step per screen: the briefing, finding an object, being at the object.
struct StoryView: View {
    @Environment(GameModel.self) private var game
    @State private var showMap = false
    @State private var showNotes = false
    @State private var confirmExit = false

    var body: some View {
        VStack(spacing: 0) {
            header
            Group {
                switch game.step {
                case .loading(let message): LoadingView(message: message)
                case .briefing: BriefingView()
                case .find(let clue): FindView(clue: clue)
                case .atObject(let visit): AtObjectView(visit: visit)
                case .failed(let message): FailedView(message: message)
                }
            }
            .frame(maxHeight: .infinity)
            .transition(.opacity)
            .animation(.easeOut(duration: 0.25), value: game.step)
        }
        .background(Palette.paper)
        .sheet(isPresented: $showMap) {
            if let plan = game.exhibition {
                ExhibitionMapSheet(plan: plan, fromRoom: game.activeClue?.fromRoom, toRoom: game.activeClue?.room,
                                   visitedRooms: game.visitedRooms)
            }
        }
        .sheet(isPresented: $showNotes) { CaseNotesSheet() }
        .confirmationDialog("Leave this case?", isPresented: $confirmExit, titleVisibility: .visible) {
            Button("Leave case", role: .destructive) { game.backToWelcome() }
        } message: {
            Text("Your evidence will be lost.")
        }
    }

    private var header: some View {
        VStack(spacing: 12) {
            HStack(spacing: 4) {
                iconButton("xmark", label: "Leave case") { confirmExit = true }
                    .frame(width: 88, alignment: .leading)
                Spacer()
                VStack(spacing: 2) {
                    Text(game.theCase?.title ?? "Your case")
                        .font(.serif(.headline, weight: .medium))
                        .lineLimit(1)
                    Text("\(game.foundCount) of \(game.targetCount) objects found")
                        .font(.caption.monospacedDigit())
                        .foregroundStyle(Palette.muted)
                }
                Spacer()
                HStack(spacing: 0) {
                    iconButton("map", label: "Floor plan") { showMap = true }
                        .disabled(game.exhibition == nil)
                    iconButton("list.clipboard", label: "Case notes") { showNotes = true }
                }
                .frame(width: 88, alignment: .trailing)
            }
            ProgressSteps(found: game.foundCount, total: game.targetCount, searching: isSearching)
        }
        .foregroundStyle(Palette.ink)
        .padding(.horizontal, 12)
        .padding(.bottom, 12)
        .overlay(alignment: .bottom) { Rectangle().fill(Palette.line).frame(height: 1) }
    }

    private var isSearching: Bool {
        if case .find = game.step { return true }
        return false
    }

    private func iconButton(_ symbol: String, label: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol)
                .font(.system(size: 17))
                .frame(width: 44, height: 44)
        }
        .accessibilityLabel(label)
    }
}

/// One segment per object: found ones in ink, the one being searched for in rust.
private struct ProgressSteps: View {
    let found: Int
    let total: Int
    let searching: Bool

    var body: some View {
        HStack(spacing: 4) {
            ForEach(0..<max(total, 1), id: \.self) { i in
                Rectangle()
                    .fill(i < found ? Palette.ink : (i == found && searching) ? Palette.rust : Palette.line)
                    .frame(height: 4)
            }
        }
        .padding(.horizontal, 12)
        .animation(.easeOut(duration: 0.3), value: found)
    }
}

// MARK: - Steps

/// A screen with scrolling content and one action pinned to the bottom.
private struct StepScreen<Content: View, Action: View>: View {
    var showsAction = true
    @ViewBuilder let content: Content
    @ViewBuilder let action: Action

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) { content }
                .padding(.horizontal, 24)
                .padding(.vertical, 24)
                .frame(maxWidth: .infinity, alignment: .leading)
        }
        .scrollIndicators(.hidden)
        .safeAreaInset(edge: .bottom) {
            if showsAction {
                VStack(spacing: 0) { action }
                    .padding(.horizontal, 24)
                    .padding(.vertical, 12)
                    .background(Palette.paper)
            }
        }
    }
}

private struct BriefingView: View {
    @Environment(GameModel.self) private var game

    var body: some View {
        StepScreen {
            if let theCase = game.theCase {
                VStack(alignment: .leading, spacing: 8) {
                    Text("New case")
                        .font(.subheadline)
                        .foregroundStyle(Palette.muted)
                    Text(theCase.title)
                        .font(.serif(.largeTitle, weight: .medium))
                        .foregroundStyle(Palette.ink)
                }
                QuestionCard(question: theCase.question)
                Text(theCase.briefing)
                    .font(.serif(.body))
                    .lineSpacing(4)
                    .foregroundStyle(Palette.ink)
                HowItWorks(count: game.targetCount)
            }
        } action: {
            Button("Start the search") { game.startSearch() }
                .buttonStyle(PrimaryButtonStyle())
        }
    }
}

/// The question the case answers: the one thing to keep in mind.
struct QuestionCard: View {
    let question: String
    var label = "The question"

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(label)
                .font(.caption.weight(.medium))
                .foregroundStyle(Palette.rust)
            Text(question)
                .font(.serif(.title2, weight: .medium))
                .foregroundStyle(Palette.ink)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(20)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Palette.card)
        .overlay(alignment: .leading) { Rectangle().fill(Palette.rust).frame(width: 3) }
    }
}

private struct HowItWorks: View {
    let count: Int

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("How it works")
                .font(.headline)
                .foregroundStyle(Palette.ink)
            row(1, "Follow the clue and the map to an object")
            row(2, "Look closely and collect the evidence")
            row(3, "Pick your next lead")
            Text("After \(count) objects, you solve the case")
                .font(.subheadline)
                .foregroundStyle(Palette.muted)
        }
    }

    private func row(_ n: Int, _ text: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 12) {
            Text("\(n)")
                .font(.subheadline.weight(.medium).monospacedDigit())
                .frame(width: 24, height: 24)
                .overlay(Circle().stroke(Palette.ink, lineWidth: 1))
            Text(text)
                .font(.body)
        }
        .foregroundStyle(Palette.ink)
    }
}

private struct FindView: View {
    let clue: Clue
    @Environment(GameModel.self) private var game

    var body: some View {
        StepScreen {
            VStack(alignment: .leading, spacing: 8) {
                Text("Find object \(game.foundCount + 1) of \(game.targetCount)")
                    .font(.subheadline)
                    .foregroundStyle(Palette.muted)
                Text(clue.text)
                    .font(.serif(.title3))
                    .lineSpacing(2)
                    .foregroundStyle(Palette.ink)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if let url = clue.object.imageURL {
                CloseUp(url: url)
            }
            if let plan = game.exhibition, let room = clue.room {
                WayCard(clue: clue, plan: plan, room: room)
            }
        } action: {
            Button("I found it") { game.foundIt() }
                .buttonStyle(PrimaryButtonStyle())
        }
        .id(clue.object.id)
    }
}

/// A close-up of the object's photo, to recognise it; the whole photo on request.
private struct CloseUp: View {
    let url: URL
    @State private var whole = false

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            ObjectPhoto(url: url, zoom: whole ? 1 : 2.2)
                .frame(height: 200)
                .clipped()
                .animation(.easeOut(duration: 0.3), value: whole)
            HStack {
                Text(whole ? "The whole object" : "A close-up of it")
                    .font(.caption)
                    .foregroundStyle(Palette.muted)
                Spacer()
                Button(whole ? "Show close-up" : "Show the whole object") { whole.toggle() }
                    .font(.caption.weight(.medium))
                    .foregroundStyle(Palette.ink)
            }
        }
    }
}

/// Where the object is and how to get there.
private struct WayCard: View {
    let clue: Clue
    let plan: ExhibitionPlan
    let room: Int
    @Environment(GameModel.self) private var game

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Room \(room)\(clue.roomName.map { " · \($0)" } ?? "")")
                .font(.headline)
                .foregroundStyle(Palette.ink)
            FloorPlanView(plan: plan, fromRoom: clue.fromRoom, toRoom: clue.room,
                          visitedRooms: game.visitedRooms, frame: .route)
                .frame(maxHeight: 240)
                .frame(maxWidth: .infinity)
            VStack(alignment: .leading, spacing: 8) {
                ForEach(Array(clue.steps.enumerated()), id: \.offset) { i, step in
                    HStack(alignment: .firstTextBaseline, spacing: 12) {
                        Text("\(i + 1)")
                            .font(.caption.monospacedDigit())
                            .foregroundStyle(Palette.muted)
                            .frame(width: 16, alignment: .leading)
                        Text(step)
                            .font(.subheadline)
                            .foregroundStyle(Palette.ink)
                    }
                }
            }
            if let why = clue.placementWhy {
                // The museum publishes no object locations: say how sure this one is.
                (Text(clue.placementFromRoomText ? "Likely here · " : "Our guess · ").fontWeight(.medium)
                 + Text(why.hasSuffix(".") ? String(why.dropLast()) : why))
                    .font(.caption)
                    .foregroundStyle(Palette.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .card()
    }
}

private struct AtObjectView: View {
    let visit: Visit
    @Environment(GameModel.self) private var game

    var body: some View {
        ScrollViewReader { proxy in
            StepScreen(showsAction: game.evidenceUnlocked && visit.leads.isEmpty) {
                VStack(alignment: .leading, spacing: 12) {
                    if let url = visit.object.imageURL {
                        ObjectPhoto(url: url)
                            .frame(height: 260)
                            .background(Palette.card)
                    }
                    VStack(alignment: .leading, spacing: 4) {
                        Text(visit.object.name)
                            .font(.serif(.title2, weight: .medium))
                            .foregroundStyle(Palette.ink)
                        Text([visit.object.place, visit.object.date].filter { !$0.isEmpty }.joined(separator: " · "))
                            .font(.subheadline)
                            .foregroundStyle(Palette.muted)
                    }
                }

                if let guess = visit.guess {
                    GuessView(guess: guess)
                        .id("guess")
                }

                if game.evidenceUnlocked {
                    VStack(alignment: .leading, spacing: 16) {
                        ForEach(visit.evidence, id: \.self) { EvidenceCard(evidence: $0) }
                        Text(visit.deduction)
                            .font(.serif(.body))
                            .lineSpacing(4)
                            .foregroundStyle(Palette.ink)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    .id("evidence")
                    .transition(.opacity)

                    if !visit.leads.isEmpty {
                        VStack(alignment: .leading, spacing: 12) {
                            Text("Pick your next lead")
                                .font(.headline)
                                .foregroundStyle(Palette.ink)
                            ForEach(visit.leads) { LeadRow(lead: $0) }
                        }
                    }
                }
            } action: {
                Button("Solve the case") { game.closeCase() }
                    .buttonStyle(PrimaryButtonStyle())
            }
            .onChange(of: game.evidenceUnlocked) { _, unlocked in
                guard unlocked else { return }
                // Keep the answered guess in view, with the evidence below it
                withAnimation(.easeOut(duration: 0.3)) { proxy.scrollTo("guess", anchor: .top) }
            }
        }
        .id(visit.object.id)
    }
}

/// The client's question at this object. The visitor guesses first; any answer reveals the
/// evidence, and the right answer is marked.
private struct GuessView: View {
    let guess: Guess
    @Environment(GameModel.self) private var game

    var body: some View {
        let done = game.evidenceUnlocked
        VStack(alignment: .leading, spacing: 12) {
            VStack(alignment: .leading, spacing: 6) {
                Text(done ? "Your guess" : "Make a guess")
                    .font(.subheadline.weight(.medium))
                    .foregroundStyle(Palette.muted)
                Text(guess.question)
                    .font(.serif(.title3))
                    .foregroundStyle(Palette.ink)
                    .fixedSize(horizontal: false, vertical: true)
            }
            ForEach(Array(guess.options.enumerated()), id: \.offset) { index, option in
                optionRow(index, option, done: done)
            }
            if done, let guessed = game.guessed {
                Text(guessed == guess.answerIndex ? "Right. Here is the evidence"
                                                  : "Not quite. Here is what the records say")
                    .font(.subheadline.weight(.medium))
                    .foregroundStyle(Palette.ink)
                    .padding(.top, 4)
            } else if !done {
                Button("Skip to the evidence") { game.skipGuess() }
                    .font(.subheadline)
                    .foregroundStyle(Palette.muted)
                    .frame(maxWidth: .infinity, alignment: .trailing)
            }
        }
        .sensoryFeedback(trigger: game.guessed) { _, new in
            new == guess.answerIndex ? .success : new == nil ? nil : .warning
        }
    }

    @ViewBuilder
    private func optionRow(_ index: Int, _ option: String, done: Bool) -> some View {
        let right = index == guess.answerIndex
        let chosen = index == game.guessed
        if done {
            // After the guess: the right answer in rust with a check, the visitor's wrong guess struck through.
            HStack(spacing: 10) {
                Image(systemName: right ? "checkmark" : chosen ? "xmark" : "circle")
                    .font(.subheadline.weight(.medium))
                    .frame(width: 18)
                    .opacity(right || chosen ? 1 : 0)
                Text(option)
                    .strikethrough(chosen && !right)
                    .multilineTextAlignment(.leading)
                Spacer(minLength: 0)
            }
            .font(.body.weight(right ? .medium : .regular))
            .foregroundStyle(right ? Palette.rust : Palette.muted)
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Palette.card)
            .overlay(Rectangle().stroke(right ? Palette.rust : Palette.line, lineWidth: right ? 1.5 : 1))
            .accessibilityElement(children: .combine)
            .accessibilityLabel("\(option)\(right ? ", the right answer" : chosen ? ", your guess" : "")")
        } else {
            Button { game.guess(index) } label: {
                Text(option)
                    .multilineTextAlignment(.leading)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, 16)
            }
            .buttonStyle(SecondaryButtonStyle())
        }
    }
}

/// A museum fact, quoted exactly, with where it comes from.
struct EvidenceCard: View {
    let evidence: Evidence

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Evidence")
                .font(.caption.weight(.medium))
                .foregroundStyle(Palette.rust)
            Text(evidence.text)
                .font(.serif(.body, weight: .medium))
                .foregroundStyle(Palette.ink)
                .fixedSize(horizontal: false, vertical: true)
            Text(evidence.source)
                .font(.caption)
                .foregroundStyle(Palette.muted)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Palette.card)
        .overlay(alignment: .leading) { Rectangle().fill(Palette.rust).frame(width: 3) }
    }
}

private struct LeadRow: View {
    let lead: Lead
    @Environment(GameModel.self) private var game

    var body: some View {
        Button { game.follow(lead) } label: {
            HStack(spacing: 12) {
                Thumbnail(url: lead.imageURL)
                VStack(alignment: .leading, spacing: 4) {
                    Text(lead.text)
                        .font(.body.weight(.medium))
                        .foregroundStyle(Palette.ink)
                        .multilineTextAlignment(.leading)
                    Text(lead.location)
                        .font(.caption)
                        .foregroundStyle(Palette.muted)
                }
                Spacer(minLength: 0)
                Image(systemName: "chevron.right")
                    .font(.subheadline)
                    .foregroundStyle(Palette.muted)
            }
            .padding(12)
            .background(Palette.card)
            .overlay(Rectangle().stroke(Palette.line, lineWidth: 1))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}

private struct LoadingView: View {
    let message: String

    var body: some View {
        VStack(spacing: 12) {
            ProgressView()
            Text(message)
                .font(.subheadline)
                .foregroundStyle(Palette.muted)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

private struct FailedView: View {
    let message: String
    @Environment(GameModel.self) private var game

    var body: some View {
        VStack(spacing: 16) {
            Text(message)
                .font(.body)
                .foregroundStyle(Palette.ink)
                .multilineTextAlignment(.center)
            Button("Try again") { game.tryAgain() }
                .buttonStyle(PrimaryButtonStyle())
        }
        .padding(24)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

// MARK: - Case notes

private struct CaseNotesSheet: View {
    @Environment(GameModel.self) private var game
    @Environment(\.dismiss) private var dismiss
    @State private var showReport = false

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 24) {
                    if let theCase = game.theCase {
                        QuestionCard(question: theCase.question)
                    }
                    if game.notes.isEmpty {
                        Text("No evidence yet. Find the first object to start your case notes.")
                            .font(.body)
                            .foregroundStyle(Palette.muted)
                    }
                    ForEach(Array(game.notes.enumerated()), id: \.element.id) { i, note in
                        NoteRow(number: i + 1, note: note)
                    }
                    Button("Report a problem with this story") { showReport = true }
                        .font(.subheadline)
                        .foregroundStyle(Palette.muted)
                }
                .padding(24)
            }
            .background(Palette.paper)
            .navigationTitle("Case notes")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } }
            }
            .sheet(isPresented: $showReport) { ReportSheet() }
        }
    }
}

/// An object in the case notes, with the evidence collected there.
struct NoteRow: View {
    let number: Int
    let note: CaseNote

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 12) {
                Thumbnail(url: note.object.imageURL)
                VStack(alignment: .leading, spacing: 4) {
                    Text("Object \(number)")
                        .font(.caption)
                        .foregroundStyle(Palette.muted)
                    Text(note.object.name)
                        .font(.serif(.body, weight: .medium))
                        .foregroundStyle(Palette.ink)
                }
            }
            ForEach(note.evidence, id: \.self) { e in
                Text(e.text)
                    .font(.subheadline)
                    .foregroundStyle(Palette.ink)
                    .padding(.leading, 12)
                    .overlay(alignment: .leading) { Rectangle().fill(Palette.rust).frame(width: 2) }
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }
}

private struct ReportSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State private var reason: String?
    @State private var note = ""
    @State private var sent = false

    private let reasons = [
        "A fact seems wrong",
        "Disrespectful or insensitive",
        "Not suitable for children",
        "Something else",
    ]

    var body: some View {
        NavigationStack {
            Group {
                if sent {
                    VStack(spacing: 12) {
                        Image(systemName: "checkmark")
                            .font(.system(size: 32))
                            .foregroundStyle(Palette.ink)
                        Text("Thank you")
                            .font(.serif(.title2, weight: .medium))
                        Text("This part of the story will be reviewed.")
                            .multilineTextAlignment(.center)
                            .foregroundStyle(Palette.muted)
                    }
                    .padding(32)
                } else {
                    Form {
                        Section("What's the problem?") {
                            ForEach(reasons, id: \.self) { item in
                                Button {
                                    reason = item
                                } label: {
                                    HStack {
                                        Text(item).foregroundStyle(Palette.ink)
                                        Spacer()
                                        if reason == item {
                                            Image(systemName: "checkmark").foregroundStyle(Palette.ink)
                                        }
                                    }
                                }
                            }
                        }
                        Section {
                            TextField("Tell us more (optional)", text: $note, axis: .vertical)
                                .lineLimit(3...6)
                        } footer: {
                            Text("Please don't include your name or other personal details.")
                        }
                    }
                }
            }
            .navigationTitle("Report a problem")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(sent ? "Close" : "Cancel") { dismiss() }
                }
                if !sent {
                    ToolbarItem(placement: .confirmationAction) {
                        Button("Send") { sent = true }
                            .disabled(reason == nil)
                    }
                }
            }
        }
    }
}
