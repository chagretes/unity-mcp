using System;
using System.Linq;
using System.Threading.Tasks;
using MCPForUnity.Editor.Constants;
using MCPForUnity.Editor.Helpers;
using MCPForUnity.Editor.Services;
using MCPForUnity.Editor.Services.Transport;
using MCPForUnity.Editor.Windows;
using UnityEditor;
using UnityEngine;

namespace MCPForUnity.Editor.Setup
{
    /// <summary>
    /// One-click setup for HTTP transport mode: configures transport settings,
    /// starts the local server, connects the bridge, and enables auto-start.
    ///
    /// Can be invoked three ways:
    ///   1. Menu item: Window > MCP For Unity > Quick Setup (HTTP)
    ///   2. Unity CLI: -executeMethod MCPForUnity.Editor.Setup.QuickSetupCommand.ExecuteFromCommandLine
    ///   3. Code:      await QuickSetupCommand.RunAsync()
    ///
    /// CLI arguments (parsed from System.Environment.GetCommandLineArgs()):
    ///   -mcpHttpUrl http://127.0.0.1:9000   Override the HTTP base URL
    ///   -mcpNoAutoStart                      Don't enable auto-start on editor load
    /// </summary>
    public static class QuickSetupCommand
    {
        /// <summary>
        /// Entry point for Unity's -executeMethod. Works in both batch and interactive mode.
        ///
        /// Usage:
        ///   Unity -projectPath /path/to/project -executeMethod MCPForUnity.Editor.Setup.QuickSetupCommand.ExecuteFromCommandLine
        ///   Unity -projectPath /path/to/project -executeMethod MCPForUnity.Editor.Setup.QuickSetupCommand.ExecuteFromCommandLine -mcpHttpUrl http://127.0.0.1:9000
        ///   Unity -batchmode -projectPath /path/to/project -executeMethod MCPForUnity.Editor.Setup.QuickSetupCommand.ExecuteFromCommandLine -mcpNoAutoStart
        /// </summary>
        public static void ExecuteFromCommandLine()
        {
            var args = Environment.GetCommandLineArgs();
            string httpUrl = GetArgValue(args, "-mcpHttpUrl");
            bool autoStart = !args.Contains("-mcpNoAutoStart");

            if (Application.isBatchMode)
            {
                // In batch mode the editor exits when the method returns.
                // Configure settings synchronously (no server start or bridge connect
                // since there's no interactive editor to connect to).
                ConfigureSettings(httpUrl, autoStart);
                Debug.Log("[MCP Quick Setup] Settings configured (batch mode).");
                Debug.Log($"[MCP Quick Setup]   Transport: HTTP Local");
                Debug.Log($"[MCP Quick Setup]   URL: {HttpEndpointUtility.GetLocalBaseUrl()}");
                Debug.Log($"[MCP Quick Setup]   Auto-start: {autoStart}");
                Debug.Log("[MCP Quick Setup] Open Unity normally to start the server and connect.");
            }
            else
            {
                // Interactive mode: run the full async setup after editor finishes loading.
                EditorApplication.delayCall += () => RunFromCommandLineAsync(httpUrl, autoStart);
            }
        }

        private static async void RunFromCommandLineAsync(string httpUrl, bool autoStart)
        {
            var result = await RunAsync(httpUrl: httpUrl, autoStart: autoStart, quiet: true);
            if (result.Success)
            {
                Debug.Log($"[MCP Quick Setup] Complete. Server: {result.HttpUrl}, Bridge: connected.");
            }
            else
            {
                Debug.LogError($"[MCP Quick Setup] Failed: {result.Error}");
            }
        }

        /// <summary>
        /// Apply settings without starting the server or connecting the bridge.
        /// Safe to call from any context including batch mode.
        /// </summary>
        public static void ConfigureSettings(string httpUrl = null, bool autoStart = true)
        {
            var config = EditorConfigurationCache.Instance;
            config.SetUseHttpTransport(true);
            config.SetHttpTransportScope("local");

            if (!string.IsNullOrEmpty(httpUrl))
            {
                HttpEndpointUtility.SaveLocalBaseUrl(httpUrl);
                config.InvalidateKey(nameof(EditorConfigurationCache.HttpBaseUrl));
            }

            if (autoStart)
            {
                EditorPrefs.SetBool(EditorPrefKeys.AutoStartOnLoad, true);
            }

            SetupWindowService.MarkSetupCompleted();
        }

        /// <summary>
        /// Run the full quick setup sequence: configure, start server, connect bridge.
        /// </summary>
        /// <param name="httpUrl">HTTP base URL (null to keep current or use default).</param>
        /// <param name="autoStart">Enable auto-start on editor load.</param>
        /// <param name="quiet">Suppress confirmation dialogs.</param>
        /// <returns>Result describing what happened.</returns>
        public static async Task<QuickSetupResult> RunAsync(
            string httpUrl = null,
            bool autoStart = true,
            bool quiet = false)
        {
            var result = new QuickSetupResult();

            try
            {
                // 1. Configure settings
                ConfigureSettings(httpUrl, autoStart);
                result.TransportConfigured = true;
                result.AutoStartEnabled = autoStart;
                result.HttpUrl = HttpEndpointUtility.GetLocalBaseUrl();

                // 2. Start local HTTP server if not already running
                if (!MCPServiceLocator.Server.IsLocalHttpServerReachable())
                {
                    bool serverStarted = MCPServiceLocator.Server.StartLocalHttpServer(quiet: quiet);
                    if (!serverStarted)
                    {
                        result.Error = "Failed to start local HTTP server. Check dependencies (Python, uv).";
                        return result;
                    }
                    result.ServerStarted = true;

                    // Wait for server to become reachable
                    bool reachable = await WaitForServerReachableAsync();
                    if (!reachable)
                    {
                        result.Error = "Server started but did not become reachable within timeout.";
                        return result;
                    }
                }
                else
                {
                    result.ServerStarted = true; // Already running
                }

                // 3. Connect the bridge
                if (!MCPServiceLocator.TransportManager.IsRunning(TransportMode.Http))
                {
                    bool bridgeStarted = await MCPServiceLocator.Bridge.StartAsync();
                    if (!bridgeStarted)
                    {
                        result.Error = "Server is running but bridge failed to connect.";
                        return result;
                    }
                }
                result.BridgeConnected = true;

                // Refresh editor window if open
                MCPForUnityEditorWindow.RequestHealthVerification();

                result.Success = true;
            }
            catch (Exception ex)
            {
                result.Error = $"Quick setup failed: {ex.Message}";
                McpLog.Error(result.Error);
            }

            return result;
        }

        private static async Task<bool> WaitForServerReachableAsync()
        {
            const int maxAttempts = 20;
            var shortDelay = TimeSpan.FromMilliseconds(500);
            var longDelay = TimeSpan.FromSeconds(2);

            for (int attempt = 0; attempt < maxAttempts; attempt++)
            {
                if (MCPServiceLocator.Server.IsLocalHttpServerReachable())
                {
                    return true;
                }

                var delay = attempt < 6 ? shortDelay : longDelay;
                try { await Task.Delay(delay); }
                catch { return false; }
            }

            return false;
        }

        private static string GetArgValue(string[] args, string key)
        {
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (string.Equals(args[i], key, StringComparison.OrdinalIgnoreCase))
                {
                    return args[i + 1];
                }
            }
            return null;
        }
    }

    public class QuickSetupResult
    {
        public bool Success;
        public bool TransportConfigured;
        public bool ServerStarted;
        public bool BridgeConnected;
        public bool AutoStartEnabled;
        public string HttpUrl;
        public string Error;
    }
}
