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


''' Conversion of objects to lines of text. '''


from . import __
from . import core as _core


class LinearizerConfiguration( __.immut.DataclassObject ):
    ''' Behaviors for standard textual linearizer. '''

    colorize: __.typx.Annotated[
        bool, __.typx.Doc( ''' Attempt to colorize? ''' )
    ] = True
    columns_constraint: __.typx.Annotated[
        _core.ColumnsConstraints,
        __.ddoc.Doc(
            ''' How to constrain text which exceeds maximum columns. ''' ),
    ] = _core.ColumnsConstraints.Complect
    columns_max: __.typx.Annotated[
        __.typx.Optional[ int ],
        __.ddoc.Doc(
            ''' How many columns per line to assume if printer does not tell.

                If ``None``, then infinite number of columns is assumed.
            ''' ),
    ] = None
    exceptionscfg: __.typx.Annotated[
        _core.ExceptionsConfiguration,
        __.ddoc.Doc( ''' Configuration pertaining to exceptions. ''' ),
    ] = __.dcls.field( default_factory = _core.ExceptionsConfiguration )
    incision_boundary: __.typx.Annotated[
        _core.IncisionBoundaries,
        __.ddoc.Doc(
            ''' Where to constrain text which exceeds maximum columns. ''' ),
    ] = _core.IncisionBoundaries.Wordsplits


class LinearizerState( __.immut.DataclassObject ):
    ''' Data transfer object for linearizer state. '''

    configuration: LinearizerConfiguration
    control: __.TextualizationControl
    colorize: __.typx.Annotated[ bool, __.ddoc.Doc( ''' Colorize? ''' ) ]
    columns_constraint: __.typx.Annotated[
        _core.ColumnsConstraints,
        __.ddoc.Doc( ''' Effective columns constraint for lines. ''' ),
    ] = _core.ColumnsConstraints.Exceed
    columns_max: __.typx.Annotated[
        __.Absential[ int ],
        __.ddoc.Doc(
            ''' Available line length (maximum columns) of target. ''' ),
    ] = __.absent

    @classmethod
    def from_configuration(
        cls,
        configuration: LinearizerConfiguration,
        control: __.TextualizationControl,
    ) -> __.typx.Self:
        colorize = __.ENRICH and control.colorize and configuration.colorize
        columns_constraint = configuration.columns_constraint
        columns_max = control.columns_max or configuration.columns_max
        if columns_max is None:
            columns_constraint = _core.ColumnsConstraints.Exceed
            columns_max = __.absent
        return cls(
            configuration = configuration,
            control = control,
            colorize = colorize,
            columns_constraint = columns_constraint,
            columns_max = columns_max )


class Linearizer( __.Linearizer ):

    configuration: __.typx.Annotated[
        LinearizerConfiguration,
        __.ddoc.Doc( ''' Default behaviors for textual linearizer. ''' ),
    ] = __.dcls.field( default_factory = LinearizerConfiguration )

    def __call__(
        self,
        control: __.TextualizationControl,
        entity: object,
        columns_max: __.Absential[ int ] = __.absent,
    ) -> tuple[ str, ... ]:
        auxdata = LinearizerState.from_configuration(
            configuration = self.configuration, control = control )
        return linearize_omni( auxdata, entity, columns_max = columns_max )


def linearize_exception_plain(
    auxdata: LinearizerState,
    exception: BaseException,
    columns_max: __.Absential[ int ] = __.absent,
) -> tuple[ str, ... ]:
    ecfg = auxdata.configuration.exceptionscfg
    tbe = __.tb.TracebackException.from_exception( exception )
    lines = [ *ecfg.interpolate( exception ) ]
    if ecfg.enable_stacktraces:
        lines.extend(
            linearize_stacktrace_plain( auxdata, tbe.stack, columns_max ) )
    lines.extend(
        _linearize_exception_coda_plain(
            auxdata, exception, columns_max,
            _ExceptionTraversal(
                level = 0,
                seen = frozenset( ( id( exception ), ) ),
                with_stacktraces = ecfg.enable_stacktraces ) ) )
    return tuple( lines )


def linearize_exception_rich(
    auxdata: LinearizerState,
    exception: BaseException,
    columns_max: __.Absential[ int ] = __.absent,
) -> tuple[ str, ... ]:
    # Rich renders catenation and groups natively, including frames we
    # may need to gate; extract first, then filter per configuration.
    ecfg = auxdata.configuration.exceptionscfg
    capture = __.io.StringIO( )
    console = __.produce_rich_console( auxdata.control, capture, columns_max )
    grouped = _is_exception_group( exception )
    if (
        not ecfg.enable_stacktraces
        and not grouped
        and not _exception_has_catenation( exception )
    ):
        console.print( exception )
        return tuple( capture.getvalue( ).split( '\n' ) )
    trace = __.rich_traceback.Traceback.extract(
        type( exception ), exception, exception.__traceback__ )
    if not ecfg.enable_stacktraces:
        _clear_rich_trace_frames( trace )
    elif not ecfg.recursive_stacktraces:
        # Member traces may sit on any stack, e.g. a group reached
        # through catenation rather than as the outer exception.
        _clear_rich_member_frames( trace )
    traceback = __.rich_traceback.Traceback( trace = trace )
    console.print( traceback )
    return tuple( capture.getvalue( ).split( '\n' ) )


def linearize_object_plain(
    auxdata: LinearizerState,
    entity: object,
    columns_max: __.Absential[ int ] = __.absent,
) -> tuple[ str, ... ]:
    # TODO? Pass configurable indentation width.
    text = (
        __.pprint.saferepr( entity ) if __.is_absent( columns_max )
        else __.pprint.pformat( entity, indent = 2, width = columns_max ) )
    return tuple( text.split( '\n' ) )


def linearize_object_rich(
    auxdata: LinearizerState,
    entity: object,
    columns_max: __.Absential[ int ] = __.absent,
) -> tuple[ str, ... ]:
    capture = __.io.StringIO( )
    console = __.produce_rich_console( auxdata.control, capture, columns_max )
    console.print( entity )
    return tuple( capture.getvalue( ).split( '\n' ) )


def linearize_omni(
    auxdata: LinearizerState,
    entity: object,
    columns_max: __.Absential[ int ] = __.absent,
) -> tuple[ str, ... ]:
    if auxdata.colorize:
        return linearize_omni_rich( auxdata, entity, columns_max )
    return linearize_omni_plain( auxdata, entity, columns_max )


def linearize_omni_plain(
    auxdata: LinearizerState,
    entity: object,
    columns_max: __.Absential[ int ] = __.absent,
) -> tuple[ str, ... ]:
    if isinstance( entity, str ):
        return linearize_text_plain( auxdata, entity, columns_max )
    if isinstance( entity, BaseException ):
        return linearize_exception_plain( auxdata, entity, columns_max )
    return linearize_object_plain( auxdata, entity, columns_max )


def linearize_omni_rich(
    auxdata: LinearizerState,
    entity: object,
    columns_max: __.Absential[ int ] = __.absent,
) -> tuple[ str, ... ]:
    if isinstance( entity, str ):
        return linearize_text_rich( auxdata, entity, columns_max )
    if isinstance( entity, BaseException ):
        return linearize_exception_rich( auxdata, entity, columns_max )
    return linearize_object_rich( auxdata, entity, columns_max )


def linearize_stacktrace_plain(
    auxdata: LinearizerState,
    stacktrace: __.tb.StackSummary,
    columns_max: __.Absential[ int ] = __.absent,
) -> tuple[ str, ... ]:
    infinite_lines = __.is_absent( columns_max )
    lines: list[ str ] = [ ]
    for frame in stacktrace:
        filename_part = f"File '{frame.filename}'"
        lineno_part = f"line {frame.lineno}" if frame.lineno else ''
        name_part = f"in {frame.name}"
        parts = ( filename_part, lineno_part, name_part )
        address = ', '.join( filter( None, parts ) )
        address_size = len( address )
        if infinite_lines or address_size <= columns_max:
            lines.append( address )
        else:
            excess_size = address_size - columns_max - 2  # sans ', '
            parts = ( lineno_part, name_part )
            address = ', '.join( filter( None, parts ) )
            address_size = len( address )
            if excess_size <= address_size:
                lines.append( filename_part )
            else:
                excess_size = columns_max - len( frame.filename ) + 4
                filename = frame.filename[ excess_size : ]
                # TODO? Drop middle rather than start.
                lines.append( f"File '... {filename}'" )
            lines.append( address )
        if frame.line:
            line = frame.line.strip( )
            # TODO? Apply Pygments to line.
            lines_ = iter(
                linearize_text_plain(
                    auxdata, line,
                    __.absent
                    if infinite_lines or columns_max <= len( '    ' )
                    else columns_max - len( '    ' ) ) )
            lines.append( "    {}".format( next( lines_ ) ) )
            lines.extend( f"      {line_}" for line_ in lines_ )
    return tuple( lines )


def linearize_stacktrace_rich(
    auxdata: LinearizerState,
    stacktrace: __.tb.StackSummary,
    columns_max: __.Absential[ int ] = __.absent,
) -> tuple[ str, ... ]:
    frames = [
        __.rich_traceback.Frame(
            frame.filename, frame.lineno or -1, frame.name, frame.line or '' )
        for frame in stacktrace ]
    stack = __.rich_traceback.Stack(
        exc_type = 'Callstack', exc_value = 'Inspection', frames = frames )
    trace = __.rich_traceback.Trace( stacks = [ stack ] )
    traceback = __.rich_traceback.Traceback( trace = trace )
    capture = __.io.StringIO( )
    console = __.produce_rich_console( auxdata.control, capture, columns_max )
    console.print( traceback )
    # TODO? Remove exception lines.
    return tuple( capture.getvalue( ).split( '\n' ) )


def linearize_text_plain(
    auxdata: LinearizerState,
    text: str,
    columns_max: __.Absential[ int ] = __.absent,
) -> tuple[ str, ... ]:
    text_no_ansi = __.remove_ansi_c1_sequences( text )
    if __.is_absent( columns_max ):
        return tuple( text_no_ansi.split( '\n' ) )
    if columns_max < 1:
        return tuple( text_no_ansi.split( '\n' ) )
    configuration = auxdata.configuration
    incise_excesses = (
        configuration.incision_boundary
        is not _core.IncisionBoundaries.Nowhere )
    incise_naturally = (
        configuration.incision_boundary
        is _core.IncisionBoundaries.Wordsplits )
    # TODO? Account for wide characters.
    return tuple( __.textwrap.wrap(
        text_no_ansi,
        break_long_words = incise_excesses,
        break_on_hyphens = incise_naturally,
        width = columns_max ) )


def linearize_text_rich(
    auxdata: LinearizerState,
    text: str,
    columns_max: __.Absential[ int ] = __.absent,
) -> tuple[ str, ... ]:
    configuration = auxdata.configuration
    text_ = __.rich_text.Text.from_ansi( text )
    infinite_lines = __.is_absent( columns_max )
    incise = (
            not infinite_lines
        and configuration.incision_boundary
            is not _core.IncisionBoundaries.Nowhere )
    capture = __.io.StringIO( )
    console = __.produce_rich_console( auxdata.control, capture, columns_max )
    console.print(
        text_,
        overflow = 'ignore' if infinite_lines else 'fold',
        no_wrap = not incise )
    return tuple( capture.getvalue( ).split( '\n' ) )


class _ExceptionTraversal( __.immut.DataclassObject ):
    ''' Traversal state for exception catenation and group rendering. '''

    level: __.typx.Annotated[
        int, __.ddoc.Doc( ''' Nesting level for indentation. ''' )
    ] = 0
    seen: __.typx.Annotated[
        frozenset[ int ],
        __.ddoc.Doc( ''' Identities of exceptions already rendered. ''' ),
    ] = frozenset( )
    with_stacktraces: __.typx.Annotated[
        bool, __.ddoc.Doc( ''' Render stacktraces at this level? ''' )
    ] = True


def _clear_rich_member_frames( trace: __.typx.Any ) -> None:
    ''' Clears frames from direct group members of a Rich trace. '''
    for stack in trace.stacks:
        for member_trace in stack.exceptions:
            _clear_rich_trace_frames( member_trace )


def _clear_rich_trace_frames( trace: __.typx.Any ) -> None:
    ''' Clears frames and syntax pointers from a Rich trace recursively. '''
    for stack in trace.stacks:
        stack.frames = [ ]
        if stack.syntax_error is not None:
            stack.syntax_error = None
        for member_trace in stack.exceptions:
            _clear_rich_trace_frames( member_trace )


def _exception_has_catenation( exception: BaseException ) -> bool:
    ''' Determines whether exception has catenation via cause or context. '''
    if isinstance( exception.__cause__, BaseException ):
        return True
    return (
        isinstance( exception.__context__, BaseException )
        and not exception.__suppress_context__ )


def _is_exception_group(
    exception: BaseException,
) -> __.typx.TypeIs[ BaseExceptionGroup[ BaseException ] ]:
    ''' Runtime check for exception groups (guard for static analysis). '''
    return isinstance( exception, BaseExceptionGroup )


def _linearize_exception_coda_plain(
    auxdata: LinearizerState,
    exception: BaseException,
    columns_max: __.Absential[ int ],
    traversal: _ExceptionTraversal,
) -> list[ str ]:
    ''' Renders catenated exception and group members following a summary. '''
    ecfg = auxdata.configuration.exceptionscfg
    lines: list[ str ] = [ ]
    catenated: __.typx.Optional[ BaseException ] = None
    label = ''
    if isinstance( exception.__cause__, BaseException ):
        catenated, label = exception.__cause__, 'Direct cause:'
    elif (
        isinstance( exception.__context__, BaseException )
        and not exception.__suppress_context__
    ):
        catenated, label = exception.__context__, 'Implicit context:'
    if catenated is not None:
        indentation = '  ' * traversal.level
        lines.append( "{indentation}{label}".format(
            indentation = indentation, label = label ) )
        lines.extend(
            _linearize_exception_node_plain(
                auxdata, catenated, columns_max,
                _ExceptionTraversal(
                    level = traversal.level + 1,
                    seen = traversal.seen,
                    with_stacktraces = traversal.with_stacktraces ) ) )
    if _is_exception_group( exception ):
        for member in exception.exceptions:
            lines.extend(
                _linearize_exception_node_plain(
                    auxdata, member, columns_max,
                    _ExceptionTraversal(
                        level = traversal.level + 1,
                        seen = traversal.seen,
                        with_stacktraces = (
                            traversal.with_stacktraces
                            and ecfg.recursive_stacktraces ) ) ) )
    return lines


def _linearize_exception_node_plain(
    auxdata: LinearizerState,
    exception: BaseException,
    columns_max: __.Absential[ int ],
    traversal: _ExceptionTraversal,
) -> list[ str ]:
    ''' Linearizes nested exception or group member with indentation. '''
    indent = '  ' * traversal.level
    if id( exception ) in traversal.seen:
        name = type( exception ).__name__
        return [ f"{indent}[{name}] (recursive reference)" ]
    ecfg = auxdata.configuration.exceptionscfg
    child = _ExceptionTraversal(
        level = traversal.level,
        seen = traversal.seen | { id( exception ) },
        with_stacktraces = traversal.with_stacktraces )
    lines = [
        f"{indent}{line}" if line else line
        for line in ecfg.interpolate( exception )
    ]
    # Frame budget derives once from the original width; the coda carries
    # the original width onward so child nodes do not discount it again.
    frame_columns = columns_max
    if not __.is_absent( columns_max ):
        if columns_max > len( indent ):
            frame_columns = columns_max - len( indent )
        else:
            frame_columns = __.absent
    if traversal.with_stacktraces and exception.__traceback__ is not None:
        frames = linearize_stacktrace_plain(
            auxdata, __.tb.extract_tb( exception.__traceback__ ),
            frame_columns )
        lines.extend(
            f"{indent}{line}" if line else line for line in frames )
    lines.extend(
        _linearize_exception_coda_plain(
            auxdata, exception, columns_max, child ) )
    return lines
