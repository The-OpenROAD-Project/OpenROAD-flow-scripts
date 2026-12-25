{
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
    openroad = {
      type = "git";
      url = "https://github.com/The-OpenROAD-Project/OpenROAD";
      submodules = true;
      rev = "7ecbe2e306a961888c17adc8eb761f51c94f06d8";
    };
    # The Yosys version in etc/yosys/MODULE.bazel.
    yosys = {
      type = "git";
      url = "https://github.com/YosysHQ/yosys";
      submodules = true;
      ref = "refs/tags/v0.72";
    };
  };
  outputs = { self, nixpkgs, flake-utils, openroad, yosys }: flake-utils.lib.eachDefaultSystem (
    system:
      let
        pkgs = nixpkgs.legacyPackages.${system};
        # The patches etc/yosys carries, without their changes to the files
        # of the Bazel build. A NNNN-abc-*.patch is against abc, which is
        # abc/ in the Yosys source. A NNNN-bazel-*.patch applies only to
        # the registry's Bazel build of Yosys and is left out.
        yosysPatches = map
          (name: pkgs.runCommand name { } ''
            ${pkgs.patchutils}/bin/filterdiff -x '*.bazel' -x '*.bzl' \
              ${pkgs.lib.optionalString (pkgs.lib.hasInfix "-abc-" name)
                "--strip=1 --addoldprefix=a/abc/ --addnewprefix=b/abc/"} \
              ${./etc/yosys/patches + "/${name}"} > $out
          '')
          (builtins.filter
            (name: pkgs.lib.hasSuffix ".patch" name
              && !(pkgs.lib.hasInfix "-bazel-" name))
            (builtins.attrNames (builtins.readDir ./etc/yosys/patches)));
        yosysPackage = yosys.packages.${system}.default.overrideAttrs (old: {
          patches = (old.patches or [ ]) ++ yosysPatches;
        });
      in {
      devShells.default = pkgs.mkShell {
        buildInputs = [
          openroad.packages.${system}.default
          yosysPackage
          pkgs.time
          pkgs.klayout
          pkgs.verilator
          pkgs.perl
          pkgs.python3
          pkgs.python3Packages.pandas
          pkgs.python3Packages.numpy
          pkgs.python3Packages.click
          pkgs.python3Packages.pyyaml
          pkgs.python3Packages.requests
          pkgs.python3Packages.yamlfix
        ];
        OPENROAD_EXE = "${openroad.packages.${system}.default}/bin/openroad";
        OPENSTA_EXE  = "${openroad.packages.${system}.default}/bin/sta";
        YOSYS_EXE    = "${yosysPackage}/bin/yosys";
        PYTHON_EXE   = "${pkgs.python3}/bin/python3";
      };
    }
  );
}
