// Local backup diagnostics. The parent owns an unlinked file for one RACE connection.
// Publish one fixed-size record with pwrite so snapshots work even inside blocking I/O.
import Foundation

final class BridgeCounters {
    private let fd: Int32
    private let lock = NSLock()
    private var state: UInt64 = 0
    private var mtu: UInt64 = 0
    private var btRx: UInt64 = 0
    private var toApp: UInt64 = 0
    private var fromApp: UInt64 = 0
    private var toBt: UInt64 = 0
    private var callbacks: UInt64 = 0
    private var lastChunk: UInt64 = 0
    private var lastRx: UInt64 = 0
    private var lastForward: UInt64 = 0
    private var lastSend: UInt64 = 0
    private var closeReason: UInt64 = 0
    private var errorCode: UInt64 = 0

    init(fd: Int32) { self.fd = fd }

    private func publish(_ change: () -> Void) {
        lock.lock()
        defer { lock.unlock() }
        change()
        // Record v1, decoded by xm4gui/engine/bridge_counters.py.
        let fields = [1, state, mtu, btRx, toApp, fromApp, toBt, callbacks,
                      lastChunk, lastRx, lastForward, lastSend, closeReason, errorCode]
        fields.withUnsafeBytes { bytes in
            var result: Int
            repeat { result = pwrite(fd, bytes.baseAddress!, bytes.count, 0) }
            while result < 0 && errno == EINTR
            // A short write should never be interpreted as a complete snapshot.
            if result != bytes.count { _ = ftruncate(fd, 0) }
        }
    }

    func opened(mtu: UInt16) {
        publish {
            state = 1
            self.mtu = UInt64(mtu)
        }
    }

    func receivedFromBluetooth(_ count: Int) {
        publish {
            btRx += UInt64(count)
            callbacks += 1
            lastChunk = UInt64(count)
            lastRx = clock_gettime_nsec_np(CLOCK_MONOTONIC)
        }
    }

    func wroteToApp(_ count: Int) {
        publish {
            toApp += UInt64(count)
            lastForward = clock_gettime_nsec_np(CLOCK_MONOTONIC)
        }
    }

    func receivedFromApp(_ count: Int) {
        publish { fromApp += UInt64(count) }
    }

    func wroteToBluetooth(_ count: Int) {
        publish {
            toBt += UInt64(count)
            lastSend = clock_gettime_nsec_np(CLOCK_MONOTONIC)
        }
    }

    func closed(reason: UInt64, code: UInt32 = 0) {
        publish {
            guard state != 2 else { return }
            state = 2
            closeReason = reason
            errorCode = UInt64(code)
        }
    }
}
