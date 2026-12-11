// RFCOMM relay adapted from xm4_optimizer. See NOTICE.
import Foundation
import IOBluetooth

final class Bridge: NSObject, IOBluetoothRFCOMMChannelDelegate {
    let fd: Int32
    var channel: IOBluetoothRFCOMMChannel?
    var source: DispatchSourceRead?

    let counters: BridgeCounters?
    init(fd: Int32, counters: BridgeCounters?) {
        self.counters = counters
        self.fd = fd
        if counters != nil {
            // Let a closed local socket return EPIPE so the final snapshot records it.
            var enabled: Int32 = 1
            _ = setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &enabled, socklen_t(MemoryLayout<Int32>.size))
        }
    }

    func start(_ channel: IOBluetoothRFCOMMChannel) {
        counters?.opened(mtu: channel.getMTU())
        self.channel = channel
        let src = DispatchSource.makeReadSource(fileDescriptor: fd, queue: .main)
        src.setEventHandler { [weak self] in self?.pump() }
        src.resume()
        source = src
    }

    // socket -> RFCOMM, split into MTU-sized frames
    func pump() {
        guard let channel = channel else { return }
        var buf = [UInt8](repeating: 0, count: 65536)
        let n = Darwin.read(fd, &buf, buf.count)
        if n <= 0 { finish(reason: n == 0 ? 1 : 2, code: n == 0 ? 0 : UInt32(bitPattern: errno)) }
        counters?.receivedFromApp(n)
        let mtu = max(Int(channel.getMTU()), 1)
        var offset = 0
        while offset < n {
            let len = min(mtu, n - offset)
            let status = buf.withUnsafeMutableBytes { raw in
                channel.writeSync(raw.baseAddress! + offset, length: UInt16(len))
            }
            if status != kIOReturnSuccess {
                FileHandle.standardError.write("rfcomm write failed: \(status)\n".data(using: .utf8)!)
                finish(reason: 3, code: UInt32(bitPattern: status))
            }
            counters?.wroteToBluetooth(len)
            offset += len
        }
    }

    // RFCOMM -> socket
    func rfcommChannelData(_ rfcommChannel: IOBluetoothRFCOMMChannel!, data dataPointer: UnsafeMutableRawPointer!, length dataLength: Int) {
        var offset = 0
        counters?.receivedFromBluetooth(dataLength)
        while offset < dataLength {
            let n = Darwin.write(fd, dataPointer + offset, dataLength - offset)
            if n <= 0 { finish(reason: 4, code: n == 0 ? 0 : UInt32(bitPattern: errno)) }
            counters?.wroteToApp(n)
            offset += n
        }
    }

    func rfcommChannelClosed(_ rfcommChannel: IOBluetoothRFCOMMChannel!) {
        finish(reason: 5)
    }

    func finish(reason: UInt64, code: UInt32 = 0) -> Never {
        counters?.closed(reason: reason, code: code)
        source?.cancel()
        channel?.close()
        Darwin.close(fd)
        exit(0)
    }
}
