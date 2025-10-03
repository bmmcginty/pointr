require "kemal"
require "json"
require "file_utils"
require "uuid"

class PointrWeb
  @sp : Process?
  @tempdir : String?
  @fh : File?
  getter! fh

  def initialize
    setup_exit_handlers
    setup
  end

  def setup
    @tempdir = "/tmp/mouse_#{UUID.random}"
    FileUtils.mkdir_p(@tempdir.not_nil!)
    pipe_path = File.join(@tempdir.not_nil!, "mousepipe")
    system("mkfifo #{pipe_path}")
    @sp = Process.new(
      command: "/usr/bin/sudo",
      args: ["/usr/bin/python3", "pointr.py", pipe_path],
      input: Process::Redirect::Close,
      output: Process::Redirect::Inherit,
      error: Process::Redirect::Inherit
    )
    sleep 1.seconds
    fd = LibC.open(pipe_path, LibC::O_WRONLY | LibC::O_NONBLOCK, 0)
    if fd < 0
      errno = Errno.value
      raise "Failed to open pipe #{pipe_path} for writing (errno=#{errno})"
    end
    LibC.close(fd)
    @fh = File.open(pipe_path, "w")
  end

  def cleanup
    if @sp
      begin
        @sp.not_nil!.terminate
      rescue error
        puts "[WARN] Could not terminate python process: #{error}"
      end
      begin
        @sp.not_nil!.wait
      rescue
      end
      @sp = nil
    end # if
    if @fh
      @fh.not_nil!.close
      @fh = nil
    end
    if @tempdir && Dir.exists?(@tempdir.not_nil!)
      FileUtils.rm_rf(@tempdir.not_nil!)
      puts "deleted #{@tempdir}"
      @tempdir = nil
    end
  end # def

  def setup_exit_handlers
    Signal::INT.trap { cleanup; exit }
    Signal::TERM.trap { cleanup; exit }
  end
end # class

def main
  pw = PointrWeb.new

  get "/" do
    File.read "pointr.html"
  end

  get "/pointr.html" do
    File.read "pointr.html"
  end

  ws "/ws" do |socket|
    socket.on_message do |msg|
      begin
        # Validate JSON
        JSON.parse(msg)
        pw.fh.puts msg
        pw.fh.flush
      rescue ex
        puts "[ERROR] Invalid JSON: #{ex.message}"
      end
    end

    socket.on_close do
      puts "[WS] Connection closed"
    end
  end # /ws

  begin
    Kemal.run do |config|
      config.server.not_nil!.bind_unix "/tmp/pointr.sock"
      File.chmod "/tmp/pointr.sock", 0o0777
    end
  rescue ex
    puts "[FATAL] #{ex.message}"
    pw.cleanup
    exit 1
  end
end # def main

main
