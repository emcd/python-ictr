# vim: set filetype=python fileencoding=utf-8:
# -*- coding: utf-8 -*-

#============================================================================#
#                                                                            #
#  Licensed under the Apache License, Version 2.0 (the "License");           #
#  you may not use this file except in compliance with the License.          #
#  You may obtain a copy of the License at                                   #
#                                                                            #
#      http://www.apache.org/licenses/LICENSE-2.0                            #
#                                                                            #
#  Unless required by applicable law or agreed to in writing, software       #
#  distributed under the License is distributed on an "AS IS" BASIS,         #
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.  #
#  See the License for the specific language governing permissions and       #
#  limitations under the License.                                            #
#                                                                            #
#============================================================================#


''' Tests for standard linearizers. '''


from unittest.mock import MagicMock

import pytest

from absence import absent

from ictr import printers as _printers
from ictr.standard import core as _core
from ictr.standard import linearizers as _linearizers


def make_auxdata(
    colorize = False, columns_max = absent, exceptionscfg = None
):
    config = _linearizers.LinearizerConfiguration( )
    if exceptionscfg:
        config = _linearizers.LinearizerConfiguration(
            exceptionscfg = exceptionscfg )
    control = MagicMock( spec = _printers.TextualizationControl )
    control.colorize = colorize
    control.columns_max = ( None if columns_max is absent else columns_max )
    return _linearizers.LinearizerState(
        configuration = config,
        control = control,
        colorize = colorize,
        columns_max = columns_max )


class Test_000_Omni_Dispatch:
    ''' linearize_omni dispatch logic. '''

    def test_000_dispatch_plain( self ):
        ''' Dispatches to plain linearizers when colorize=False. '''
        auxdata = make_auxdata( colorize = False )
        # Should produce plain text
        lines = _linearizers.linearize_omni( auxdata, {'a': 1} )
        assert lines == ("{'a': 1}",)

    def test_010_dispatch_rich( self ):
        ''' Dispatches to rich linearizers when colorize=True. '''
        from ictr.standard import __ as std_imports
        if not std_imports.ENRICH: pytest.skip("Rich not available")

        auxdata = make_auxdata( colorize = True )
        lines = _linearizers.linearize_omni( auxdata, {'a': 1} )
        # Rich formatting is different or at least valid
        assert "a" in "".join(lines)


class Test_100_Object_Plain:
    ''' linearize_object_plain. '''

    def test_100_simple_object( self ):
        ''' Linearizes simple object. '''
        auxdata = make_auxdata()
        lines = _linearizers.linearize_object_plain( auxdata, {'a': 1} )
        assert lines == ("{'a': 1}",)

    def test_130_columns_max( self ):
        ''' Linearizes with columns_max constraint. '''
        auxdata = make_auxdata()
        obj = {'a': 1, 'b': 2, 'c': 3}
        lines = _linearizers.linearize_object_plain(
            auxdata, obj, columns_max = 10 )
        # pprint should wrap
        assert len(lines) > 1


class Test_200_Exception_Plain:
    ''' linearize_exception_plain. '''

    def test_200_message_only( self ):
        ''' Exception message without stack trace. '''
        ecfg = _core.ExceptionsConfiguration( enable_stacktraces = False )
        auxdata = make_auxdata( exceptionscfg = ecfg )
        exc = ValueError("msg")
        lines = _linearizers.linearize_exception_plain( auxdata, exc )
        assert lines == ("[ValueError] msg",)

    def test_210_with_stacktrace( self ):
        ''' Exception with stack trace. '''
        ecfg = _core.ExceptionsConfiguration( enable_stacktraces = True )
        auxdata = make_auxdata( exceptionscfg = ecfg )
        try:
            raise ValueError("msg")
        except ValueError as e:
            exc = e

        lines = _linearizers.linearize_exception_plain( auxdata, exc )
        assert "[ValueError] msg" in lines
        # Check for stack trace parts
        assert any( "File" in line for line in lines )

    def test_220_cause_catenation( self ):
        ''' Explicit cause renders with labeling. '''
        ecfg = _core.ExceptionsConfiguration( enable_stacktraces = False )
        auxdata = make_auxdata( exceptionscfg = ecfg )
        try:
            try:
                raise TypeError("inner bad")
            except TypeError as exc:
                raise ValueError("outer failed") from exc
        except ValueError as exc:
            catenated = exc

        lines = _linearizers.linearize_exception_plain( auxdata, catenated )
        assert lines[ 0 ] == "[ValueError] outer failed"
        assert "Direct cause:" in lines
        cause_index = lines.index( "Direct cause:" )
        assert lines[ cause_index + 1 ] == "  [TypeError] inner bad"

    def test_230_implicit_context( self ):
        ''' Implicit context renders when not suppressed. '''
        ecfg = _core.ExceptionsConfiguration( enable_stacktraces = False )
        auxdata = make_auxdata( exceptionscfg = ecfg )
        try:
            raise TypeError("inner bad")
        except TypeError as exc:
            inner = exc
        catenated = ValueError("outer failed")
        catenated.__context__ = inner

        lines = _linearizers.linearize_exception_plain( auxdata, catenated )
        assert "Implicit context:" in lines
        context_index = lines.index( "Implicit context:" )
        assert lines[ context_index + 1 ] == "  [TypeError] inner bad"

    def test_240_suppressed_context( self ):
        ''' Raise from None suppresses context rendering. '''
        ecfg = _core.ExceptionsConfiguration( enable_stacktraces = False )
        auxdata = make_auxdata( exceptionscfg = ecfg )
        try:
            try:
                raise TypeError("inner bad")
            except TypeError:
                raise ValueError("outer failed") from None
        except ValueError as exc:
            catenated = exc

        lines = _linearizers.linearize_exception_plain( auxdata, catenated )
        assert lines == ("[ValueError] outer failed",)

    def test_250_group_flat( self ):
        ''' Group members render indented with count. '''
        ecfg = _core.ExceptionsConfiguration( enable_stacktraces = False )
        auxdata = make_auxdata( exceptionscfg = ecfg )
        group = ExceptionGroup(
            "outer", [ ValueError("error 1"), TypeError("error 2") ] )
        lines = _linearizers.linearize_exception_plain( auxdata, group )
        assert lines == (
            "[ExceptionGroup] outer (2 sub-exceptions)",
            "  [ValueError] error 1",
            "  [TypeError] error 2",
        )
        solo = ExceptionGroup( "solo", [ ValueError("only") ] )
        solo_lines = _linearizers.linearize_exception_plain( auxdata, solo )
        assert solo_lines[ 0 ] == "[ExceptionGroup] solo (1 sub-exception)"

    def test_260_group_nested( self ):
        ''' Nested groups preserve nesting with deeper indentation. '''
        ecfg = _core.ExceptionsConfiguration( enable_stacktraces = False )
        auxdata = make_auxdata( exceptionscfg = ecfg )
        group = ExceptionGroup(
            "outer",
            [
                ValueError("error 1"),
                ExceptionGroup(
                    "inner", [ KeyError("2a"), TypeError("2b") ] ),
                RuntimeError("error 3"),
            ] )
        lines = _linearizers.linearize_exception_plain( auxdata, group )
        assert lines[ 0 ] == "[ExceptionGroup] outer (3 sub-exceptions)"
        assert "  [ValueError] error 1" in lines
        assert "  [ExceptionGroup] inner (2 sub-exceptions)" in lines
        assert "    [KeyError] '2a'" in lines
        assert "    [TypeError] 2b" in lines
        assert "  [RuntimeError] error 3" in lines

    def test_270_group_stacktrace_gating( self ):
        ''' Member stacktraces render only with recursive_stacktraces. '''
        try:
            raise ValueError("member bad")
        except ValueError as member:
            saved = member
        try:
            raise ExceptionGroup( "outer", [ saved ] )
        except ExceptionGroup as exc:
            grouped = exc

        ecfg = _core.ExceptionsConfiguration( enable_stacktraces = True )
        auxdata = make_auxdata( exceptionscfg = ecfg )
        lines = _linearizers.linearize_exception_plain( auxdata, grouped )
        file_lines = [ line for line in lines if "File" in line ]
        assert len( file_lines ) == 1

        ecfg_recursive = _core.ExceptionsConfiguration(
            enable_stacktraces = True, recursive_stacktraces = True )
        auxdata_recursive = make_auxdata( exceptionscfg = ecfg_recursive )
        lines_recursive = _linearizers.linearize_exception_plain(
            auxdata_recursive, grouped )
        file_lines_recursive = [
            line for line in lines_recursive if "File" in line ]
        assert len( file_lines_recursive ) == 2

    def test_280_recursive_reference( self ):
        ''' Cyclic chains terminate with a marker. '''
        ecfg = _core.ExceptionsConfiguration( enable_stacktraces = False )
        auxdata = make_auxdata( exceptionscfg = ecfg )
        exc = ValueError("loopy")
        exc.__cause__ = exc
        lines = _linearizers.linearize_exception_plain( auxdata, exc )
        assert lines[ 0 ] == "[ValueError] loopy"
        assert lines[ 1 ] == "Direct cause:"
        assert "(recursive reference)" in lines[ 2 ]

    def test_290_narrow_nested_group_width( self ):
        ''' Narrow widths do not underflow in nested group frames. '''
        ecfg = _core.ExceptionsConfiguration(
            enable_stacktraces = True, recursive_stacktraces = True )
        auxdata = make_auxdata( exceptionscfg = ecfg )
        try:
            raise ValueError("member bad")
        except ValueError as member:
            saved_member = member
        grouped = ExceptionGroup(
            "outer", [ ExceptionGroup( "inner", [ saved_member ] ) ] )
        for width in ( 9, 10 ):
            lines = _linearizers.linearize_exception_plain(
                auxdata, grouped, columns_max = width )
            combined = "\n".join(lines)
            assert "member bad" in combined
            assert "File" in combined


class Test_300_Stacktrace_Plain:
    ''' linearize_stacktrace_plain. '''

    def test_300_basic_frame( self ):
        ''' Basic frame formatting. '''
        auxdata = make_auxdata()
        # Mock StackSummary
        Frame = MagicMock()
        Frame.filename = 'file.py'
        Frame.lineno = 10
        Frame.name = 'func'
        Frame.line = 'code'
        stack = [Frame]

        lines = _linearizers.linearize_stacktrace_plain( auxdata, stack )
        assert "File 'file.py', line 10, in func" in lines
        assert "    code" in lines

    def test_310_columns_max_wrapping( self ):
        ''' Stack trace frame wrapping with columns_max. '''
        auxdata = make_auxdata()
        Frame = MagicMock()
        Frame.filename = 'long_filename_path_to_file.py'
        Frame.lineno = 10
        Frame.name = 'function_name'
        Frame.line = 'code'
        stack = [Frame]

        # Very narrow width to force wrap
        lines = _linearizers.linearize_stacktrace_plain(
            auxdata, stack, columns_max = 20 )
        # Should split filename and address
        # Check logic: if address_size > columns_max
        assert any( "line 10, in function_name" in line for line in lines )
        # With 20 columns, it truncates significantly
        assert any( "File '... " in line for line in lines )


class Test_400_Text_Plain:
    ''' linearize_text_plain. '''

    def test_400_simple_text( self ):
        ''' Simple text pass-through. '''
        auxdata = make_auxdata()
        lines = _linearizers.linearize_text_plain( auxdata, "line1\nline2" )
        assert lines == ("line1", "line2")

    def test_410_wrapping( self ):
        ''' Text wrapping with columns_max. '''
        auxdata = make_auxdata()
        text = "This is a long line that should wrap."
        lines = _linearizers.linearize_text_plain(
            auxdata, text, columns_max = 10 )
        assert len(lines) > 1
        assert lines[0] == "This is a"


class Test_500_Rich_Variants:
    ''' Rich variants. '''

    def test_500_object_rich( self ):
        ''' Rich object linearization. '''
        from ictr.standard import __ as std_imports
        if not std_imports.ENRICH: pytest.skip("Rich not available")

        auxdata = make_auxdata( colorize = True )
        # Real Rich output
        lines = _linearizers.linearize_object_rich( auxdata, {'a':1} )
        # Rich formats dict like:
        # {
        #     'a': 1
        # }
        # or similar depending on width.
        assert len(lines) > 0
        assert "a" in "".join(lines)

    def test_510_text_rich( self ):
        ''' Rich text linearization. '''
        from ictr.standard import __ as std_imports
        if not std_imports.ENRICH: pytest.skip("Rich not available")

        auxdata = make_auxdata( colorize = True )
        lines = _linearizers.linearize_text_rich( auxdata, "text" )
        # Rich should output text, possibly with styles if provided
        assert "text" in lines[0]

    def test_520_exception_rich( self ):
        ''' Rich exception linearization. '''
        from ictr.standard import __ as std_imports
        if not std_imports.ENRICH: pytest.skip("Rich not available")

        exc = ValueError("msg")

        # Test without stacktrace
        ecfg = _core.ExceptionsConfiguration( enable_stacktraces = False )
        auxdata_ns = make_auxdata( colorize = True, exceptionscfg = ecfg )
        lines = _linearizers.linearize_exception_rich( auxdata_ns, exc )
        # Rich printing of exception object might just be str(exc)
        assert any( "msg" in line for line in lines )

        # Test with stacktrace
        ecfg_s = _core.ExceptionsConfiguration( enable_stacktraces = True )
        auxdata_s = make_auxdata( colorize = True, exceptionscfg = ecfg_s )
        lines = _linearizers.linearize_exception_rich( auxdata_s, exc )
        # Rich Traceback has frames if available, or just exception
        # if not raised. It usually includes exception type name.
        assert any( "ValueError" in line for line in lines )

    def test_530_stacktrace_rich( self ):
        ''' Rich stacktrace linearization. '''
        from ictr.standard import __ as std_imports
        if not std_imports.ENRICH: pytest.skip("Rich not available")

        auxdata = make_auxdata( colorize = True )
        # Mock StackSummary
        Frame = MagicMock()
        Frame.filename = 'file.py'
        Frame.lineno = 10
        Frame.name = 'func'
        Frame.line = 'code'
        stack = [Frame]

        lines = _linearizers.linearize_stacktrace_rich( auxdata, stack )
        assert len(lines) > 0
        # Check for some content
        combined = "".join(lines)
        assert "file.py" in combined or "func" in combined

    def test_540_group_rich( self ):
        ''' Exception groups render members in rich mode. '''
        from ictr.standard import __ as std_imports
        if not std_imports.ENRICH: pytest.skip("Rich not available")

        group = ExceptionGroup( "outer", [ ValueError("error 1") ] )
        for stacktraces in ( False, True ):
            ecfg = _core.ExceptionsConfiguration(
                enable_stacktraces = stacktraces )
            auxdata = make_auxdata(
                colorize = True, exceptionscfg = ecfg )
            lines = _linearizers.linearize_exception_rich( auxdata, group )
            combined = _printers.remove_ansi_c1_sequences( "\n".join(lines) )
            assert "ExceptionGroup" in combined
            assert "error 1" in combined

    def test_550_catenation_rich_no_stacktrace( self ):
        ''' Catenated exceptions render in rich mode without stacktraces. '''
        from ictr.standard import __ as std_imports
        if not std_imports.ENRICH: pytest.skip("Rich not available")

        try:
            try:
                raise TypeError("inner bad")
            except TypeError as exc:
                raise ValueError("outer failed") from exc
        except ValueError as exc:
            catenated = exc

        ecfg = _core.ExceptionsConfiguration( enable_stacktraces = False )
        auxdata = make_auxdata( colorize = True, exceptionscfg = ecfg )
        lines = _linearizers.linearize_exception_rich( auxdata, catenated )
        combined = _printers.remove_ansi_c1_sequences( "\n".join(lines) )
        assert "outer failed" in combined
        assert "inner bad" in combined
        assert 'raise TypeError("inner bad")' not in combined
        assert "test_530_standard_linearizers.py" not in combined

    def test_560_group_rich_frame_gating( self ):
        ''' Raised members honor stacktrace gating in rich mode. '''
        from ictr.standard import __ as std_imports
        if not std_imports.ENRICH: pytest.skip("Rich not available")

        try:
            raise ValueError("member bad")
        except ValueError as member:
            saved_member = member
        try:
            raise ExceptionGroup( "outer", [ saved_member ] )
        except ExceptionGroup as exc:
            grouped = exc

        def render( stacktraces, recursive ):
            ecfg = _core.ExceptionsConfiguration(
                enable_stacktraces = stacktraces,
                recursive_stacktraces = recursive )
            auxdata = make_auxdata(
                colorize = True, exceptionscfg = ecfg )
            lines = _linearizers.linearize_exception_rich( auxdata, grouped )
            return _printers.remove_ansi_c1_sequences( "\n".join(lines) )

        combined = render( False, True )
        assert "member bad" in combined
        assert 'raise ValueError("member bad")' not in combined
        assert "test_530_standard_linearizers.py" not in combined

        combined = render( True, False )
        assert "member bad" in combined
        assert 'raise ExceptionGroup( "outer", [ saved_member ] )' in combined
        assert 'raise ValueError("member bad")' not in combined

        combined = render( True, True )
        assert 'raise ValueError("member bad")' in combined

    def test_570_catenated_group_rich_frame_gating( self ):
        ''' Groups reached through catenation honor member gating. '''
        from ictr.standard import __ as std_imports
        if not std_imports.ENRICH: pytest.skip("Rich not available")

        try:
            raise ValueError("member bad")
        except ValueError as member:
            saved_member = member
        try:
            raise ExceptionGroup( "outer", [ saved_member ] )
        except ExceptionGroup as exc:
            grouped = exc
        outer = RuntimeError("outer failed")
        outer.__cause__ = grouped
        try:
            raise outer
        except RuntimeError as exc:
            raised_outer = exc

        def render( recursive ):
            ecfg = _core.ExceptionsConfiguration(
                enable_stacktraces = True,
                recursive_stacktraces = recursive )
            auxdata = make_auxdata(
                colorize = True, exceptionscfg = ecfg )
            lines = _linearizers.linearize_exception_rich(
                auxdata, raised_outer )
            return _printers.remove_ansi_c1_sequences( "\n".join(lines) )

        combined = render( False )
        assert "outer failed" in combined
        assert "member bad" in combined
        assert "raise outer" in combined
        assert 'raise ExceptionGroup( "outer", [ saved_member ] )' in combined
        assert 'raise ValueError("member bad")' not in combined

        combined = render( True )
        assert 'raise ValueError("member bad")' in combined
