// Local socket fixture for the instrumented RFCOMM delegate. No Bluetooth access.
import Foundation

let args = CommandLine.arguments
let dataFD = Int32(args[4])!
let counters = BridgeCounters(fd: Int32(args[5])!)
let relay = Bridge(fd: dataFD, counters: counters)
counters.opened(mtu: 512)
print("OK 512")
fflush(stdout)
if args[2] == "stall" {
    for index in 0..<14 {
        var request = [UInt8](repeating: 0, count: 12)
        let count = recv(dataFD, &request, request.count, MSG_WAITALL)
        guard count == request.count else { exit(2) }
        counters.receivedFromApp(count)
        counters.wroteToBluetooth(count)
        if index < 13 {
            var frame: [UInt8] = [5, 0x5B, 10, 1, 3, 4, 0, 1, 1, 0] + Array(request[8..<12])
            frame += Array(repeating: 0, count: 256)
            frame.withUnsafeMutableBytes { raw in
                relay.rfcommChannelData(nil, data: raw.baseAddress!, length: raw.count)
            }
        }
    }
    var byte: UInt8 = 0
    _ = read(dataFD, &byte, 1)
} else {
    var size: Int32 = 4096
    _ = setsockopt(dataFD, SOL_SOCKET, SO_SNDBUF, &size, socklen_t(MemoryLayout<Int32>.size))
    var data = [UInt8](repeating: 42, count: 512 * 1024)
    data.withUnsafeMutableBytes { raw in
        relay.rfcommChannelData(nil, data: raw.baseAddress!, length: raw.count)
    }
}
relay.rfcommChannelClosed(nil)
