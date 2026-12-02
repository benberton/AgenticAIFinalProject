import SwiftUI

// MARK: - The exhibition (from the story server, backend/agent/exhibition.py)
//
// Museum Rietberg's real collection floor (Smaragd, level −1): rooms, doors and
// themes from the museum's room-text booklet. Which object is in which case is simulated.

struct ExhibitionPlan: Decodable, Hashable {
    struct Room: Decodable, Hashable, Identifiable {
        let id: Int
        let name: String
        /// A name short enough to print inside the room on the plan, e.g. "Masks".
        let short: String?
        let intro: String
        let x, y, w, h: Double
        let cases: [Case]
        /// An Africa room the story uses.
        let story: Bool?
        /// Where the intro comes from, e.g. "Summarised from Museum Rietberg's room text".
        let source: String?

        var rect: CGRect { CGRect(x: x, y: y, width: w, height: h) }
        var isStory: Bool { story == true }
    }
    struct Case: Decodable, Hashable, Identifiable {
        let id: String
        let x, y: Double          // fractions of the room's width and height
        let objects: [String]
    }
    struct Door: Decodable, Hashable {
        let a, b: Int
        let x, y: Double
        /// Gap in the wall; a wide one means the two rooms share one open hall.
        let width: Double?
        let side: String           // wall of room a the door is on
    }
    struct Entrance: Decodable, Hashable {
        let room: Int
        let x, y: Double
        let label: String
    }
    /// Parts of the floor that are not collection rooms: stairs, the special exhibition, WC.
    struct Area: Decodable, Hashable {
        let name: String
        let x, y, w, h: Double
    }

    let title: String
    let note: String
    let entrance: Entrance
    let rooms: [Room]
    let areas: [Area]?
    let doors: [Door]

    func room(_ id: Int?) -> Room? { rooms.first { $0.id == id } }

    var storyRooms: [Room] { rooms.filter(\.isStory) }

    var bounds: CGRect {
        let all = rooms.map(\.rect) + (areas ?? []).map { CGRect(x: $0.x, y: $0.y, width: $0.w, height: $0.h) }
        return all.reduce(CGRect.null) { $0.union($1) }
    }

    /// The Africa wing and the room with the entrance stairs.
    var wing: CGRect {
        (storyRooms.map(\.rect) + [room(entrance.room)?.rect].compactMap { $0 })
            .reduce(CGRect.null) { $0.union($1) }
            .insetBy(dx: -1, dy: -1)
    }

    func casePoint(_ room: Room, _ c: Case) -> CGPoint {
        CGPoint(x: room.x + c.x * room.w, y: room.y + c.y * room.h)
    }

    /// The rooms on the shortest way from one room to another, and the doors between them.
    func path(from start: Int, to goal: Int) -> (rooms: [Int], doors: [CGPoint]) {
        var previous: [Int: (Int, Door)] = [:]
        var queue = [start]
        var seen: Set = [start]
        while !queue.isEmpty {
            let room = queue.removeFirst()
            if room == goal { break }
            for door in doors where door.a == room || door.b == room {
                let next = door.a == room ? door.b : door.a
                if seen.insert(next).inserted {
                    previous[next] = (room, door)
                    queue.append(next)
                }
            }
        }
        var rooms = [goal], points: [CGPoint] = []
        var room = goal
        while let (from, door) = previous[room] {
            points.insert(CGPoint(x: door.x, y: door.y), at: 0)
            rooms.insert(from, at: 0)
            room = from
        }
        return (rooms, points)
    }
}

// MARK: - Floor plan

/// The collection floor seen from above, drawn like the plan in the museum's booklet:
/// Africa rooms in ink, the rest of the floor in pencil, the way to the next object in rust.
struct FloorPlanView: View {
    enum Frame { case wholeFloor, wing, route }

    let plan: ExhibitionPlan
    /// Where the visitor is: a case they found something in, or nil for the entrance.
    var fromRoom: Int? = nil
    var fromCase: String? = nil
    /// Where they are going.
    var toRoom: Int? = nil
    var toCase: String? = nil
    /// Cases the visitor already found an object in.
    var foundCases: Set<String> = []
    var frame: Frame = .wing

    private var startRoom: Int { fromRoom ?? plan.entrance.room }
    private var route: (rooms: [Int], doors: [CGPoint]) {
        guard let toRoom else { return ([startRoom], []) }
        return plan.path(from: startRoom, to: toRoom)
    }

    /// The part of the floor to draw.
    private var shown: CGRect {
        switch frame {
        case .wholeFloor:
            return plan.bounds
        case .wing:
            return plan.wing
        case .route:
            guard toRoom != nil else { return plan.wing }
            let rect = route.rooms.compactMap { plan.room($0)?.rect }.reduce(CGRect.null) { $0.union($1) }
            if rect.isNull { return plan.wing }
            // Within one room, show a margin of the rooms around it, so the map still reads as a place
            return rect.insetBy(dx: route.rooms.count == 1 ? -4 : -1.5, dy: route.rooms.count == 1 ? -4 : -1.5)
        }
    }

    var body: some View {
        let b = shown
        GeometryReader { geo in
            let scale = min(geo.size.width / b.width, geo.size.height / b.height)
            let offset = CGPoint(x: (geo.size.width - b.width * scale) / 2, y: (geo.size.height - b.height * scale) / 2)
            let map = { (p: CGPoint) in CGPoint(x: offset.x + (p.x - b.minX) * scale, y: offset.y + (p.y - b.minY) * scale) }
            let mapRect = { (r: CGRect) in CGRect(origin: map(r.origin), size: CGSize(width: r.width * scale, height: r.height * scale)) }

            ZStack(alignment: .topLeading) {
                Canvas { ctx, size in
                    ctx.clip(to: Path(CGRect(origin: .zero, size: size)))

                    // Rooms: the rest of the floor in pencil, the Africa rooms in ink.
                    for room in plan.rooms where !room.isStory {
                        ctx.stroke(Path(mapRect(room.rect)), with: .color(Palette.muted.opacity(0.35)), lineWidth: 0.75)
                    }
                    for room in plan.storyRooms {
                        let r = mapRect(room.rect)
                        ctx.fill(Path(r), with: .color(room.id == toRoom ? Palette.rust.opacity(0.08) : Palette.card))
                    }
                    for room in plan.storyRooms {
                        ctx.stroke(Path(mapRect(room.rect)), with: .color(Palette.ink), lineWidth: 1.25)
                    }

                    // Stairs, special exhibition, WC
                    for area in plan.areas ?? [] {
                        let r = mapRect(CGRect(x: area.x, y: area.y, width: area.w, height: area.h))
                        ctx.fill(Path(r), with: .color(Palette.muted.opacity(0.08)))
                        ctx.stroke(Path(r), with: .color(Palette.muted.opacity(0.35)), lineWidth: 0.75)
                    }

                    // Doors: gaps in the walls. Wide gaps join rooms that share one hall.
                    for door in plan.doors {
                        let p = map(CGPoint(x: door.x, y: door.y))
                        let gap = (door.width ?? 2.2) * scale
                        let horizontal = door.side == "north" || door.side == "south"
                        let r = horizontal ? CGRect(x: p.x - gap / 2, y: p.y - 2, width: gap, height: 4)
                                           : CGRect(x: p.x - 2, y: p.y - gap / 2, width: 4, height: gap)
                        let inWing = plan.room(door.a)?.isStory == true || plan.room(door.b)?.isStory == true
                        ctx.fill(Path(r), with: .color(inWing ? Palette.card : Palette.paper))
                    }

                    // Cases: small vitrines. Filled where you found something.
                    for room in plan.storyRooms {
                        for c in room.cases where !(room.id == toRoom && c.id == toCase) {
                            let p = map(plan.casePoint(room, c))
                            let r = CGRect(x: p.x - 4, y: p.y - 4, width: 8, height: 8)
                            if foundCases.contains(c.id) {
                                ctx.fill(Path(roundedRect: r, cornerRadius: 1.5), with: .color(Palette.ink.opacity(0.7)))
                            } else {
                                ctx.fill(Path(roundedRect: r, cornerRadius: 1.5), with: .color(Palette.card))
                                ctx.stroke(Path(roundedRect: r, cornerRadius: 1.5), with: .color(Palette.muted.opacity(0.7)), lineWidth: 1)
                            }
                        }
                    }

                    // Route from where you are to the next case
                    if let start = start(), let goal = goal() {
                        var path = Path()
                        path.move(to: map(start))
                        for p in route.doors { path.addLine(to: map(p)) }
                        path.addLine(to: map(goal))
                        ctx.stroke(path, with: .color(Palette.rust),
                                   style: StrokeStyle(lineWidth: 2.5, lineCap: .round, lineJoin: .round, dash: [5, 4]))
                        let s = map(start)
                        ctx.fill(Path(ellipseIn: CGRect(x: s.x - 6, y: s.y - 6, width: 12, height: 12)), with: .color(Palette.ink))
                        ctx.stroke(Path(ellipseIn: CGRect(x: s.x - 6, y: s.y - 6, width: 12, height: 12)),
                                   with: .color(Palette.card), lineWidth: 2)
                    }
                    // The next object's case, on top of everything
                    if let goal = goal() {
                        let g = map(goal)
                        let r = CGRect(x: g.x - 6, y: g.y - 6, width: 12, height: 12)
                        ctx.fill(Path(roundedRect: r, cornerRadius: 2), with: .color(Palette.rust))
                        ctx.stroke(Path(roundedRect: r, cornerRadius: 2), with: .color(Palette.card), lineWidth: 2)
                    }
                }

                // Room labels: number, and the short name where it fits
                ForEach(plan.rooms.filter { shown.contains(CGPoint(x: $0.x + 0.5, y: $0.y + 0.5)) }) { room in
                    let corner = map(CGPoint(x: room.x, y: room.y))
                    let width = room.w * scale - 6
                    let isTarget = room.id == toRoom
                    VStack(alignment: .leading, spacing: 0) {
                        Text("\(room.id)")
                            .font(.system(size: 11, weight: room.isStory ? .semibold : .regular).monospacedDigit())
                        if room.isStory, let short = room.short, width > 30 {
                            Text(short)
                                .font(.system(size: 9))
                                .lineLimit(2)
                                .minimumScaleFactor(0.8)
                                .foregroundStyle(isTarget ? Palette.rust : Palette.muted)
                        }
                    }
                    .foregroundStyle(isTarget ? Palette.rust : room.isStory ? Palette.ink : Palette.muted.opacity(0.7))
                    // A backing in the room's own fill, so the route passes under the label, not through it
                    .padding(.horizontal, 2)
                    .background {
                        if room.isStory {
                            ZStack { Palette.card; if isTarget { Palette.rust.opacity(0.08) } }
                        }
                    }
                    .frame(width: max(width + 4, 16), alignment: .leading)
                    .offset(x: corner.x + 2, y: corner.y + 3)
                }
            }
            .clipped()
        }
        .aspectRatio(b.width / b.height, contentMode: .fit)
        .accessibilityElement()
        .accessibilityLabel(accessibilityText)
    }

    private func start() -> CGPoint? {
        if let room = plan.room(fromRoom), let c = room.cases.first(where: { $0.id == fromCase }) {
            return plan.casePoint(room, c)
        }
        if fromRoom == nil || fromRoom == plan.entrance.room {
            return CGPoint(x: plan.entrance.x, y: plan.entrance.y)
        }
        guard let room = plan.room(fromRoom) else { return nil }
        return CGPoint(x: room.rect.midX, y: room.rect.midY)
    }

    private func goal() -> CGPoint? {
        guard let room = plan.room(toRoom), let c = room.cases.first(where: { $0.id == toCase }) else { return nil }
        return plan.casePoint(room, c)
    }

    private var accessibilityText: String {
        guard let to = plan.room(toRoom) else { return "Floor plan of the Africa rooms" }
        return "Floor plan. Go to room \(to.id), \(to.name), case \(toCase ?? "")."
    }
}

/// The Africa rooms of the collection floor, opened from the story screen's header.
struct ExhibitionMapSheet: View {
    let plan: ExhibitionPlan
    var fromRoom: Int?
    var fromCase: String?
    var toRoom: Int?
    var toCase: String?
    var foundCases: Set<String> = []
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Africa rooms 13–21")
                            .font(.serif(.title3, weight: .medium))
                            .foregroundStyle(Palette.ink)
                        Text("Smaragd, level −1. You arrive by the stairs in Room 1; China and Japan fill the rest of the floor")
                            .font(.subheadline)
                            .foregroundStyle(Palette.muted)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    FloorPlanView(plan: plan, fromRoom: fromRoom, fromCase: fromCase, toRoom: toRoom, toCase: toCase,
                                  foundCases: foundCases, frame: .wing)
                        .frame(maxHeight: 520)
                        .frame(maxWidth: .infinity)
                    HStack(spacing: 16) {
                        legend("You") { Circle().fill(Palette.ink) }
                        legend("Next") { RoundedRectangle(cornerRadius: 2).fill(Palette.rust) }
                        legend("Found") { RoundedRectangle(cornerRadius: 1.5).fill(Palette.ink.opacity(0.7)) }
                        legend("Case") { RoundedRectangle(cornerRadius: 1.5).stroke(Palette.muted.opacity(0.7), lineWidth: 1) }
                    }
                    .font(.caption)
                    Rectangle().fill(Palette.line).frame(height: 1)
                    ForEach(plan.storyRooms.sorted { $0.id < $1.id }) { room in
                        roomRow(room)
                    }
                    Text(plan.note)
                        .font(.caption)
                        .foregroundStyle(Palette.muted)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .padding(20)
            }
            .background(Palette.paper)
            .navigationTitle("Floor plan")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } }
            }
        }
    }

    private func roomRow(_ room: ExhibitionPlan.Room) -> some View {
        let isTarget = room.id == toRoom
        let visited = room.cases.contains { foundCases.contains($0.id) }
        return HStack(alignment: .firstTextBaseline, spacing: 12) {
            Text("\(room.id)")
                .font(.system(.subheadline, weight: .semibold).monospacedDigit())
                .foregroundStyle(isTarget ? Palette.rust : Palette.ink)
                .frame(width: 24, alignment: .leading)
            VStack(alignment: .leading, spacing: 4) {
                HStack(spacing: 8) {
                    Text(room.name)
                        .font(.serif(.headline, weight: .medium))
                        .foregroundStyle(isTarget ? Palette.rust : Palette.ink)
                    if isTarget {
                        Text("Next").font(.caption.weight(.medium)).foregroundStyle(Palette.rust)
                    } else if visited {
                        Image(systemName: "checkmark").font(.caption).foregroundStyle(Palette.muted)
                    }
                }
                Text(room.intro)
                    .font(.subheadline)
                    .foregroundStyle(Palette.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private func legend(_ label: String, @ViewBuilder _ mark: () -> some View) -> some View {
        HStack(spacing: 6) {
            mark().frame(width: 10, height: 10)
            Text(label).foregroundStyle(Palette.muted)
        }
    }
}
