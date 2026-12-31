// The 1.5.3 updater and existing project associations start GeoPointMapper.exe.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text.RegularExpressions;

[assembly: AssemblyTitle("GeoPoint Mapper 2")]
[assembly: AssemblyFileVersion("2.0.0.0")]

internal static class LegacyLauncher
{
    private static void Main()
    {
        // Keep the original quoting of project paths and the caller's working directory.
        string arguments = Regex.Replace(Environment.CommandLine, "^(\"[^\"]*\"|\\S+)\\s*", "");
        string app = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "GeoPointMapper2.exe");
        Process.Start(new ProcessStartInfo(app, arguments) { UseShellExecute = false });
    }
}
