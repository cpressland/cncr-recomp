// The app's window: Play when the game is built; otherwise building it, the
// first time (from the player's own Steam copy, found or chosen) and after an
// update that needs it.
import SwiftUI
import UniformTypeIdentifiers

struct SetupView: View {
    @ObservedObject var installer: Installer
    var play: () -> Void = {}
    var checkForUpdates: () -> Void = {}

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            header
            switch installer.phase {
            case .needTools: NeedTools(installer: installer)
            case .choose: Choose(installer: installer)
            case .working: Working(installer: installer)
            case .failed(let why): Failed(installer: installer, why: why)
            case .ready: Ready(play: play, checkForUpdates: checkForUpdates)
            }
        }
        .padding(28)
        .frame(width: 560)
    }

    private var header: some View {
        HStack(spacing: 14) {
            Image(nsImage: NSApp.applicationIconImage ?? NSImage())
                .resizable().frame(width: 64, height: 64)
            VStack(alignment: .leading, spacing: 3) {
                Text(title).font(.title2.weight(.semibold))
                Text(subtitle).foregroundStyle(.secondary)
            }
        }
    }
}

extension SetupView {
    private var version: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""
    }
    private var title: String {
        if installer.phase == .ready { return Paths.title }
        return installer.needsGame ? "Set up \(Paths.title)" : "Updating \(Paths.title)"
    }
    private var subtitle: String {
        if installer.phase == .ready { return version.isEmpty ? "Ready to play." : "Ready to play. Version \(version)." }
        return installer.needsGame ? "The game is built on this Mac, once, before its first run."
                                   : "This version needs the game rebuilt. Your saves and settings are kept."
    }
}

// ---- ready ----------------------------------------------------------------

private struct Ready: View {
    let play: () -> Void
    let checkForUpdates: () -> Void

    var body: some View {
        HStack {
            Button("Check for Updates…", action: checkForUpdates)
            Spacer()
            Button(action: play) {
                Label("Play", systemImage: "play.fill").frame(minWidth: 120)
            }
            .controlSize(.large)
            .keyboardShortcut(.defaultAction)
        }
        .padding(.top, 4)
    }
}

// ---- the player's own copy ----------------------------------------------------

private struct Choose: View {
    @ObservedObject var installer: Installer

    /// README.md, Getting the game: the Mac's Steam won't install a Windows game.
    static let command = "steamcmd +@sSteamCmdForcePlatformType windows +force_install_dir \"$HOME/Games/CnCRenegade\" "
        + "+login YOUR_STEAM_NAME +app_update 2229890 validate +quit"

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            if installer.steam != nil {
                Text("It is built from your own Steam copy, which is only read. That takes about 10 minutes "
                     + "and 6 GB of space; your Mac stays free to use meanwhile.")
                    .fixedSize(horizontal: false, vertical: true)
            } else {
                Text("It is built from your own Steam copy of Command & Conquer Renegade. Steam on a Mac won't "
                     + "download a Windows game, so fetch it with Valve's steamcmd (brew install --cask steamcmd), "
                     + "with your Steam name in this line in Terminal:")
                    .fixedSize(horizontal: false, vertical: true)
                HStack(alignment: .top) {
                    Text(Choose.command).font(.caption.monospaced()).textSelection(.enabled)
                        .fixedSize(horizontal: false, vertical: true)
                    Spacer()
                    Button(installer.copied ? "Copied" : "Copy") {
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(Choose.command, forType: .string)
                        installer.copied = true
                    }
                }
                .padding(10)
                .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.08)))
                Text("Don't own it? [Command & Conquer Renegade on Steam](https://store.steampowered.com/app/2229890/)")
                    .font(.callout)
            }
            folder
            if let why = installer.notGame {
                Label(why, systemImage: "exclamationmark.triangle.fill").font(.callout)
                    .fixedSize(horizontal: false, vertical: true)
            }
            HStack {
                if installer.steam == nil { Button("Look Again") { installer.look() } }
                Spacer()
                Button("Build Renegade") { installer.start() }
                    .keyboardShortcut(.defaultAction)
                    .disabled(installer.steam == nil)
            }
            .padding(.top, 6)
        }
    }

    private var folder: some View {
        HStack(spacing: 12) {
            Image(systemName: installer.steam == nil ? "folder.badge.questionmark" : "checkmark.circle.fill")
                .font(.title2)
                .foregroundStyle(installer.steam == nil ? Color.secondary : Color.green)
                .frame(width: 28)
            VStack(alignment: .leading, spacing: 2) {
                Text(installer.steam == nil ? "No copy found yet" : "Your copy of Renegade").font(.headline)
                Text(installer.steam?.path ?? "The folder with Game.exe in it: choose it, or drop it here")
                    .font(.callout).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
            }
            Spacer()
            Button("Use Files I Already Have…") { installer.picking = true }
        }
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 10)
            .fill(installer.dropping ? Color.accentColor.opacity(0.15) : Color.secondary.opacity(0.08)))
        .overlay(RoundedRectangle(cornerRadius: 10)
            .strokeBorder(installer.dropping ? Color.accentColor : Color.clear, lineWidth: 2))
        .fileImporter(isPresented: $installer.picking, allowedContentTypes: [.folder]) { result in
            if case .success(let url) = result { installer.choose(url) }
        }
        .onDrop(of: [.fileURL], isTargeted: $installer.dropping) { providers in
            _ = providers.first?.loadObject(ofClass: URL.self) { url, _ in
                if let url { DispatchQueue.main.async { installer.choose(url) } }
            }
            return true
        }
    }
}

// ---- building ---------------------------------------------------------------

private struct Working: View {
    @ObservedObject var installer: Installer

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text(installer.stepCount > 0
                     ? "Step \(installer.stepIndex) of \(installer.stepCount): \(installer.step)"
                     : installer.step)
                    .font(.headline)
                Spacer()
                TimelineView(.periodic(from: installer.started, by: 1)) { ctx in
                    Text(elapsed(ctx.date)).monospacedDigit().foregroundStyle(.secondary)
                }
            }
            if let f = installer.fraction {
                ProgressView(value: f)
            } else {
                ProgressView().progressViewStyle(.linear)
            }
            Text(installer.log.last ?? " ")
                .font(.caption.monospaced()).foregroundStyle(.secondary)
                .lineLimit(1).truncationMode(.tail)
            DisclosureGroup("Details", isExpanded: $installer.showDetails) {
                LogView(lines: installer.log).frame(height: 180)
            }
            HStack {
                Text("You can use your Mac as normal meanwhile.")
                    .font(.callout).foregroundStyle(.secondary)
                Spacer()
                Button("Cancel") { installer.cancel() }
            }
        }
    }

    private func elapsed(_ now: Date) -> String {
        let s = max(0, Int(now.timeIntervalSince(installer.started)))
        return String(format: "%d:%02d", s / 60, s % 60)
    }
}

private struct LogView: View {
    let lines: [String]

    var body: some View {
        ScrollViewReader { scroll in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 0) {
                    ForEach(Array(lines.suffix(800).enumerated()), id: \.offset) { i, line in
                        Text(line).font(.caption.monospaced()).textSelection(.enabled).id(i)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(6)
            }
            .background(Color(nsColor: .textBackgroundColor))
            .clipShape(RoundedRectangle(cornerRadius: 6))
            .onChange(of: lines.count) { scroll.scrollTo(min(lines.count, 800) - 1, anchor: .bottom) }
        }
    }
}

private struct Failed: View {
    @ObservedObject var installer: Installer
    let why: String

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Label { Text(why) } icon: {
                Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
            }
            .fixedSize(horizontal: false, vertical: true)
            if !installer.log.isEmpty {
                LogView(lines: installer.log).frame(height: 140)
            }
            HStack {
                Button("Show Log") { NSWorkspace.shared.open(Paths.installLog) }
                Spacer()
                if installer.needsGame {
                    Button("Back") { installer.phase = .choose }
                }
                Button("Try Again") { installer.start() }.keyboardShortcut(.defaultAction)
            }
        }
    }
}

private struct NeedTools: View {
    @ObservedObject var installer: Installer

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Building the game needs Apple's Command Line Tools for Xcode, a free download of about 1 GB. Xcode itself isn't needed.")
                .fixedSize(horizontal: false, vertical: true)
            if installer.askedForTools {
                HStack(spacing: 8) {
                    ProgressView().controlSize(.small)
                    Text("Waiting for the Command Line Tools to finish installing…").foregroundStyle(.secondary)
                }
            }
            HStack {
                Spacer()
                Button("Install Command Line Tools") { installer.askedForTools = true; installer.installTools() }
                    .keyboardShortcut(.defaultAction)
                    .disabled(installer.askedForTools)
            }
        }
    }
}
