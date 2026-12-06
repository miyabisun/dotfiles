return {
  "mrjones2014/smart-splits.nvim",
  version = ">=1.0.0",
  init = function()
    vim.g.smart_splits_multiplexer_integration = false
  end,
  opts = {
    log_level = "error",
    multiplexer_integration = false,
  },
}
