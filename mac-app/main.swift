import AppKit
import CoreMotion

struct Quat {
    var w: Double, x: Double, y: Double, z: Double
    var inverse: Quat { Quat(w: w, x: -x, y: -y, z: -z) }
    static func * (a: Quat, b: Quat) -> Quat {
        Quat(w: a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z,
             x: a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
             y: a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
             z: a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w)
    }
}

/// Reads the AirPods and sends yaw (+ left), pitch (+ down), roll (+ right) in degrees.
final class Tracker {
    let host: String
    let port: UInt16
    var yaw = 0.0, pitch = 0.0, roll = 0.0
    var sent = 0
    var lastReading = Date.distantPast
    var problem: String?
    /// Off: left and right are measured around the vertical. On: around the wearer's own head, so it works lying down
    private(set) var lying = false
    /// While this is set, nothing is sent. The wearer is getting into position
    private(set) var centreTime: Date?
    private let manager = CMHeadphoneMotionManager()
    private var reference: Quat?
    private var heading = Quat(w: 1, x: 0, y: 0, z: 0)
    private var address = sockaddr_in()
    private let fd: Int32

    init(host: String, port: UInt16) {
        self.host = host
        self.port = port
        fd = socket(AF_INET, SOCK_DGRAM, 0)
        address.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        address.sin_family = sa_family_t(AF_INET)
        address.sin_port = port.bigEndian
        if inet_pton(AF_INET, host, &address.sin_addr) != 1 {
            problem = "\(host) is not a valid IP address"
        }
    }

    func startIfNeeded() {
        guard manager.isDeviceMotionAvailable, !manager.isDeviceMotionActive else { return }
        manager.startDeviceMotionUpdates(to: .main) { [weak self] motion, _ in
            guard let self = self, let motion = motion else { return }
            let q = motion.attitude.quaternion
            self.update(Quat(w: q.w, x: q.x, y: q.y, z: q.z))
        }
    }

    /// Lying down needs time to get into place. The pages also recentre themselves after 7 seconds without readings
    static let countdown = 8.0

    func setLying(_ on: Bool) {
        lying = on
        centre()
    }

    func centre() {
        reference = nil
        centreTime = lying ? Date().addingTimeInterval(Tracker.countdown) : nil
    }

    private func update(_ q: Quat) {
        if let time = centreTime {
            lastReading = Date()
            if Date() < time { return }
            centreTime = nil
            reference = nil
            NSSound(named: "Glass")?.play()
        }
        if reference == nil {
            reference = q
            // Which way is the wearer facing? (the sensor's y axis, seen from above)
            let f = q * Quat(w: 0, x: 0, y: 1, z: 0) * q.inverse
            let angle = atan2(f.y, f.x)
            heading = Quat(w: cos(angle / 2), x: 0, y: 0, z: sin(angle / 2))
        }
        guard let start = reference else { return }
        // Movement since centring, with x forward, y left and z up
        let r: Quat
        if lying {
            // Seen from the head as it was when centred: z runs through the top of the head
            let quarter = Quat(w: 0.5.squareRoot(), x: 0, y: 0, z: 0.5.squareRoot())
            r = quarter.inverse * (start.inverse * q) * quarter
        } else {
            // Seen from the room: z is straight up
            r = heading.inverse * (q * start.inverse) * heading
        }
        let deg = 180.0 / Double.pi
        yaw = deg * atan2(2 * (r.w * r.z + r.x * r.y), 1 - 2 * (r.y * r.y + r.z * r.z))
        pitch = deg * asin(max(-1, min(1, 2 * (r.w * r.y - r.z * r.x))))
        roll = deg * atan2(2 * (r.w * r.x + r.y * r.z), 1 - 2 * (r.x * r.x + r.y * r.y))
        lastReading = Date()
        send()
    }

    private func send() {
        var packet = [UInt8]("/SceneRotator/ypr\0\0\0,fff\0\0\0\0".utf8)
        for value in [yaw, pitch, roll] {
            let bits = Float(value).bitPattern.bigEndian
            withUnsafeBytes(of: bits) { packet.append(contentsOf: $0) }
        }
        let target = address
        let size = socklen_t(MemoryLayout<sockaddr_in>.size)
        let count = packet.count
        let result = withUnsafePointer(to: target) { pointer in
            pointer.withMemoryRebound(to: sockaddr.self, capacity: 1) { addr in
                sendto(fd, packet, count, 0, addr, size)
            }
        }
        if result == count {
            sent += 1
            problem = nil
        } else {
            problem = "Could not send: " + String(cString: strerror(errno))
        }
    }
}

final class SenderApp: NSObject, NSApplicationDelegate {
    let tracker: Tracker
    let label = NSTextField(labelWithString: "Starting")
    let modes = NSSegmentedControl(labels: ["Sitting", "Lying down"], trackingMode: .selectOne,
                                   target: nil, action: nil)
    var lastTick = 0
    var window: NSWindow?
    var timer: Timer?
    var activity: NSObjectProtocol?

    init(tracker: Tracker) {
        self.tracker = tracker
        super.init()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        // Stops macOS slowing this app down while the browser covers it
        activity = ProcessInfo.processInfo.beginActivity(
            options: [.userInitiatedAllowingIdleSystemSleep, .latencyCritical],
            reason: "Sending head movement")

        label.font = NSFont.monospacedDigitSystemFont(ofSize: 14, weight: .regular)
        label.maximumNumberOfLines = 0
        label.frame = NSRect(x: 20, y: 60, width: 380, height: 120)
        modes.target = self
        modes.action = #selector(changeMode)
        modes.selectedSegment = 0
        modes.frame = NSRect(x: 18, y: 196, width: 220, height: 28)
        let button = NSButton(title: "Centre", target: self, action: #selector(centre))
        button.frame = NSRect(x: 14, y: 14, width: 110, height: 32)

        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 420, height: 240),
                         styleMask: [.titled, .closable, .miniaturizable],
                         backing: .buffered, defer: false)
        w.title = "AirPods Sender"
        w.isReleasedWhenClosed = false
        w.contentView?.addSubview(modes)
        w.contentView?.addSubview(label)
        w.contentView?.addSubview(button)
        w.center()
        w.makeKeyAndOrderFront(nil)
        window = w
        NSApp.activate(ignoringOtherApps: true)

        timer = Timer.scheduledTimer(timeInterval: 0.2, target: self,
                                     selector: #selector(refresh), userInfo: nil, repeats: true)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    @objc func centre() { tracker.centre() }

    @objc func changeMode() { tracker.setLying(modes.selectedSegment == 1) }

    @objc func refresh() {
        tracker.startIfNeeded()
        let access = CMHeadphoneMotionManager.authorizationStatus()
        if access == .denied || access == .restricted {
            label.stringValue = "Motion access is off.\nTurn on AirPods Sender in System Settings >\nPrivacy & Security > Motion & Fitness,\nthen reopen this app."
        } else if Date().timeIntervalSince(tracker.lastReading) > 2 {
            label.stringValue = "Waiting for your AirPods.\nPut both in and select them\nin the Mac's Sound menu."
        } else if let time = tracker.centreTime {
            let left = max(0, Int(time.timeIntervalSinceNow.rounded(.up)))
            if left != lastTick && left >= 1 && left <= 3 { NSSound(named: "Tink")?.play() }
            lastTick = left
            label.stringValue = "Lie down and look straight up.\nCentring in \(left) seconds.\nYou will hear a chime when it is done."
        } else {
            label.stringValue = String(
                format: "Yaw %.0f°   Pitch %.0f°   Roll %.0f°\nSent %ld readings to ",
                tracker.yaw, tracker.pitch, tracker.roll, tracker.sent)
                + "\(tracker.host):\(tracker.port)\n" + (tracker.problem ?? "Sending")
        }
    }
}

let host = UserDefaults.standard.string(forKey: "host") ?? "127.0.0.1"
let application = NSApplication.shared
let sender = SenderApp(tracker: Tracker(host: host, port: 3001))
application.delegate = sender
application.setActivationPolicy(.regular)
application.run()
